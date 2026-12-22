// Checks that the Dart classifier reproduces the Python model.
//
// Fixtures come from `python -m src.export_mobile`. For a larger check against
// real test articles, set PARITY_FILE to a file written by
// `python -m src.export_mobile --parity-file <path>` (not committed: it contains dataset text).
import 'dart:convert';
import 'dart:io';

import 'package:fake_news_detector/classifier.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final model = FakeNewsClassifier.fromJsonString(File('assets/model.json').readAsStringSync());

  void checkCases(List<dynamic> cases) {
    var checked = 0;
    for (final c in cases.cast<Map<String, dynamic>>()) {
      final title = c['title'] as String, text = c['text'] as String;
      final cleaned = TextCleaner.clean(TextCleaner.combine(title, text));
      expect(cleaned, c['cleaned'], reason: 'cleaning differs for: $title');
      if (cleaned.isEmpty) continue;
      final p = model.predict(title, text);
      expect(p.score, closeTo((c['score'] as num).toDouble(), 1e-4), reason: 'score: $title');
      expect(p.fakeProbability, closeTo((c['probability'] as num).toDouble(), 1e-4),
          reason: 'probability: $title');
      checked++;
    }
    expect(checked, greaterThan(0));
  }

  test('model loads', () {
    expect(model.vocabularySize, greaterThan(1000));
    expect(model.modelName, isNotEmpty);
  });

  test('matches Python on hand-written cases', () {
    checkCases(jsonDecode(File('test/fixtures/parity_cases.json').readAsStringSync()) as List);
  });

  final parityFile = Platform.environment['PARITY_FILE'];
  test('matches Python on dataset test articles', () {
    final cases = jsonDecode(File(parityFile!).readAsStringSync()) as List;
    checkCases(cases);
    // ignore: avoid_print
    print('checked ${cases.length} dataset articles');
  }, skip: parityFile == null ? 'set PARITY_FILE to run' : false);

  test('cleaning keeps the headline and removes the Reuters dateline', () {
    expect(
      TextCleaner.clean(TextCleaner.combine('Senate passes bill', 'WASHINGTON (Reuters) - Lawmakers voted.')),
      'Senate passes bill . Lawmakers voted.',
    );
    expect(TextCleaner.clean('don\u2019t'), TextCleaner.clean('don t'));
  });

  test('empty input is rejected', () {
    expect(() => model.predict('', ''), throwsArgumentError);
    expect(() => model.predict('   ', '\n\t'), throwsArgumentError);
  });

  test('unusual input does not crash and gives a valid probability', () {
    for (final t in ['\u00dcn\u00efc\u00f6d\u00e9 \u2713 \u{1F600}', 'x' * 5000, 'zzqqxx unknownword']) {
      final p = model.predict(t, '');
      expect(p.fakeProbability, inInclusiveRange(0, 1));
      expect(p.confidence, greaterThanOrEqualTo(0.5));
    }
  });

  test('short input is flagged', () {
    expect(model.predict('Short headline', '').isShort, isTrue);
  });
}
