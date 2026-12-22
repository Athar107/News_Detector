import 'dart:convert';
import 'dart:io';

import 'package:fake_news_detector/analysis.dart';
import 'package:fake_news_detector/classifier.dart';
import 'package:flutter_test/flutter_test.dart';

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

  test('article extraction finds headline and paragraphs, skips menus', () {
    const page = '<html><head><meta property="og:title" content="Big story"></head><body>'
        '<nav><p>Menu link that is long enough to count as a paragraph</p></nav><article>'
        '<p>The minister said the plan would go ahead next week, officials confirmed.</p>'
        '<p>short</p><script>var x = 1;</script></article></body></html>';
    final (t, b) = extractArticle(page);
    expect(t, 'Big story');
    expect(b, 'The minister said the plan would go ahead next week, officials confirmed.');
    expect(() => extractArticle('<html><body><p>tiny</p></body></html>'), throwsA(isA<ArticleFetchException>()));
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
