import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:fake_news_detector/analysis.dart';
import 'package:fake_news_detector/classifier.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  final model = FakeNewsClassifier.fromJsonString(File('assets/model.json').readAsStringSync());
  final cases = (jsonDecode(File('test/fixtures/analysis_cases.json').readAsStringSync()) as List)
      .cast<Map<String, dynamic>>();

  test('writing checks match Python', () {
    for (final c in cases) {
      final got = writingSignals(c['title'] as String, c['text'] as String);
      final want = (c['signals'] as List).cast<Map<String, dynamic>>();
      expect(got.map((s) => s.key).toList(), want.map((s) => s['key']).toList());
      for (var i = 0; i < got.length; i++) {
        expect(got[i].warn, want[i]['warn'], reason: '${want[i]['key']} for "${c['title']}"');
        expect(got[i].detail, want[i]['detail'], reason: '${want[i]['key']} for "${c['title']}"');
      }
    }
  });

  test('word highlights match Python', () {
    for (final c in cases) {
      final title = c['title'] as String, text = c['text'] as String;
      if (TextCleaner.clean(TextCleaner.combine(title, text)).isEmpty) continue;
      final got = wordHighlights(model, title, text);
      final want = (c['highlights'] as List).cast<List>();
      expect(got.map((e) => e.$1).toList(), want.map((e) => e[0]).toList(), reason: title);
      for (var i = 0; i < got.length; i++) {
        expect(got[i].$2, closeTo((want[i][1] as num).toDouble(), 1e-4), reason: '${got[i].$1} in $title');
      }
    }
  });

  test('reliability check matches Python', () {
    var checked = 0;
    for (final c in cases.where((c) => c.containsKey('reliability'))) {
      final title = c['title'] as String, text = c['text'] as String;
      final got = assessReliability(model, title, text, model.predict(title, text));
      final want = c['reliability'] as Map<String, dynamic>;
      expect(got.level.name, want['level'], reason: title);
      expect(got.reasons, (want['reasons'] as List).cast<String>(), reason: title);
      checked++;
    }
    expect(checked, greaterThan(20));
    expect(cases.map((c) => (c['reliability'] as Map?)?['level']).toSet(),
        containsAll(['good', 'caution', 'unsupported']));
  });

  test('sentence split and effects match Python', () {
    for (final c in cases) {
      final title = c['title'] as String, text = c['text'] as String;
      final sents = splitSentences(text);
      expect(sents, (c['sentences'] as List).cast<String>(), reason: title);
      final got = sentenceEffects(model, title, sents);
      final want = (c['effects'] as List).map((e) => (e as num).toDouble()).toList();
      expect(got.length, want.length);
      for (var i = 0; i < got.length; i++) {
        expect(got[i], closeTo(want[i], 1e-4), reason: '${sents[i]} in $title');
      }
    }
  });

  test('checking many headlines skips blank lines and flags other languages', () {
    final rows = checkMany(model, [
      'Senate passes stopgap bill to avert government shutdown',
      '   ',
      'SHOCKING: Doctors HATE this one trick, share before it gets banned!',
      'Lahore mein shadeed barish ka silsila jari, mehkama mosmiyat ne hidayat jari kar di',
    ]);
    expect(rows, hasLength(3));
    expect(rows[0].prediction!.isFake, isFalse);
    expect(rows[1].prediction!.isFake, isTrue);
    expect(rows[2].reliability!.noVerdict, isTrue);
  });

  test('article extraction finds headline and paragraphs, skips menus', () {
    const para = 'The minister said the plan would go ahead next week, officials confirmed on Tuesday after '
        'a long meeting with regional leaders and business groups in the capital.';
    const page = '<html><head><meta property="og:title" content="Big story"></head><body>'
        '<nav><p>Menu link that is long enough to count as a paragraph</p></nav><article>'
        '<p>$para</p><p>short</p><p>$para</p><p>$para</p><script>var x = 1;</script></article></body></html>';
    final (t, b) = extractArticle(page);
    expect(t, 'Big story');
    expect(b, '$para\n\n$para\n\n$para');
    expect(() => extractArticle('<html><body><p>tiny</p></body></html>'), throwsA(isA<ArticleFetchException>()));
    // a list or home page with little article text
    expect(
        () => extractArticle('<html><body><p>$para</p></body></html>'),
        throwsA(isA<ArticleFetchException>().having((e) => e.message, 'message', contains('very little'))));
  });

  test('link errors are explained in plain words', () async {
    expect(fetchFailureMessage(TimeoutException('t')), contains('too long'));
    expect(fetchFailureMessage(Exception('XMLHttpRequest error'), onWeb: true), webLinkLimitation);
    expect(fetchFailureMessage(Exception('Failed host lookup: x'), onWeb: false), contains('Could not find'));
    expect(statusMessage(403), contains('blocks automatic reading'));
    expect(statusMessage(404), contains('not found'));
    Future<String> messageFor(MockClient c) async {
      try {
        await fetchArticle('example.com/story', client: c);
      } on ArticleFetchException catch (e) {
        return e.message;
      }
      throw StateError('expected an error');
    }

    expect(await messageFor(MockClient((_) async => http.Response('', 403))), contains('blocks'));
    expect(await messageFor(MockClient((_) async => throw http.ClientException('Failed host lookup: example.com'))),
        contains('Could not find'));
    Uri? seen;
    await messageFor(MockClient((r) async {
      seen = r.url;
      return http.Response('<p>tiny</p>', 200);
    }));
    expect(seen.toString(), 'https://example.com/story');
  });

  test('report contains verdict, checks and disclaimer', () {
    final r = model.predict('Senate passes budget', 'Lawmakers approved the plan on Tuesday, officials said.');
    final report = buildReport(
      title: 'Senate passes budget',
      text: 'Lawmakers approved the plan.',
      result: r,
      signals: writingSignals('Senate passes budget', 'Lawmakers approved the plan.'),
      disclaimer: model.disclaimer,
    );
    expect(report, contains('Verdict: Looks like'));
    expect(report, contains('Writing checks:'));
    expect(report, contains(model.disclaimer));
  });
}
