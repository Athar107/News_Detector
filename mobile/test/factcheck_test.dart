import 'dart:convert';

import 'package:fake_news_detector/factcheck.dart';
import 'package:fake_news_detector/share.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

const sample = {
  'claims': [
    {
      'text': 'A miracle remedy cures diabetes overnight',
      'claimant': 'Social media posts',
      'claimDate': '2024-03-01T00:00:00Z',
      'claimReview': [
        {
          'publisher': {'name': 'AFP Fact Check', 'site': 'factcheck.afp.com'},
          'url': 'https://factcheck.afp.com/example',
          'title': 'No, this remedy does not cure diabetes',
          'reviewDate': '2024-03-05T10:00:00Z',
          'textualRating': 'False',
          'languageCode': 'en',
        },
        {'publisher': {'site': 'example.org'}, 'url': '', 'textualRating': 'False'},
      ],
    },
    {
      'text': 'Senate passed the budget',
      'claimReview': [
        {'publisher': {'site': 'politifact.com'}, 'url': 'https://politifact.com/x', 'textualRating': 'Mostly True'},
      ],
    },
  ],
};

void main() {
  test('rating tone', () {
    expect(ratingTone('False'), RatingTone.falseClaim);
    expect(ratingTone('Pants on Fire!'), RatingTone.falseClaim);
    expect(ratingTone('Mostly false'), RatingTone.falseClaim);
    expect(ratingTone('Misleading'), RatingTone.falseClaim);
    expect(ratingTone('Half True'), RatingTone.mixed);
    expect(ratingTone('Missing context'), RatingTone.mixed);
    expect(ratingTone('Mostly True'), RatingTone.mixed);
    expect(ratingTone('True'), RatingTone.trueClaim);
    expect(ratingTone('Correct attribution'), RatingTone.trueClaim);
    expect(ratingTone('Explainer'), RatingTone.unknown);
  });

  test('search text is the headline, else the first sentence, without links, cut at a word', () {
    expect(factCheckQuery('  Senate passes   budget ', 'Body.'), 'Senate passes budget');
    expect(factCheckQuery('', 'First sentence here. Second one.'), 'First sentence here.');
    expect(factCheckQuery('Look https://x.com/a now', ''), 'Look now');
    final long = factCheckQuery('word ' * 60, '');
    expect(long.length, lessThanOrEqualTo(150));
    expect(long.endsWith('word'), isTrue);
  });

  test('parses claims and reviews, skipping reviews without a link', () {
    final r = parseFactChecks(sample);
    expect(r, hasLength(2));
    expect(r[0].rating, 'False');
    expect(r[0].publisher, 'AFP Fact Check');
    expect(r[0].date, '2024-03-05');
    expect(r[0].tone, RatingTone.falseClaim);
    expect(r[1].publisher, 'politifact.com');
    expect(parseFactChecks({}), isEmpty);
  });

  test('search sends query and key, and explains errors', () async {
    Uri? seen;
    final ok = MockClient((req) async {
      seen = req.url;
      return http.Response(jsonEncode(sample), 200);
    });
    final r = await searchFactChecks('miracle cure', 'KEY123', client: ok);
    expect(r, hasLength(2));
    expect(seen!.host, 'factchecktools.googleapis.com');
    expect(seen!.queryParameters['query'], 'miracle cure');
    expect(seen!.queryParameters['key'], 'KEY123');

    Future<FactCheckException> errorFor(int code, String body) async {
      try {
        await searchFactChecks('q', 'K', client: MockClient((_) async => http.Response(body, code)));
      } on FactCheckException catch (e) {
        return e;
      }
      throw StateError('expected an error');
    }

    expect((await errorFor(400, '{"error":{"details":[{"reason":"API_KEY_INVALID"}]}}')).needsKey, isTrue);
    expect((await errorFor(403, '{}')).needsKey, isTrue);
    expect((await errorFor(500, '{}')).message, contains('500'));
    expect(() => searchFactChecks('q', ''), throwsA(isA<FactCheckException>().having((e) => e.needsKey, 'needsKey', true)));
    final offline = MockClient((_) async => throw Exception('no network'));
    expect(() => searchFactChecks('q', 'K', client: offline), throwsA(isA<FactCheckException>()));
  });

  test('shared text: links become link checks, text keeps a short first line as headline', () {
    final link = parseShared('Look at this https://news.example.com/story?id=1.');
    expect(link!.isLink, isTrue);
    expect(link.url, 'https://news.example.com/story?id=1');

    final text = parseShared('Port workers end strike\nDock workers returned to work on Thursday.');
    expect(text!.isLink, isFalse);
    expect(text.title, 'Port workers end strike');
    expect(text.body, 'Dock workers returned to work on Thursday.');

    final long = 'word ' * 40;
    final paragraph = parseShared('$long https://x.com/a');
    expect(paragraph!.isLink, isFalse);
    expect(paragraph.title, '');

    expect(parseShared('   '), isNull);
  });
}
