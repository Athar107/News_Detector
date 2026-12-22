// ignore_for_file: deprecated_member_use
import 'dart:io';

import 'package:fake_news_detector/classifier.dart';
import 'package:fake_news_detector/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final model = FakeNewsClassifier.fromJsonString(File('assets/model.json').readAsStringSync());

  Future<void> pumpApp(WidgetTester tester) async {
    tester.view.physicalSize = const Size(1170, 2532);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(FakeNewsApp(classifier: Future.value(model)));
    await tester.pumpAndSettle();
  }

  testWidgets('empty input shows a message, not a result', (tester) async {
    await pumpApp(tester);
    expect(find.text('Fake News Detector'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('analyze')));
    await tester.tap(find.byKey(const Key('analyze')));
    await tester.pumpAndSettle();
    expect(find.text('Please enter a headline and/or article text.'), findsOneWidget);
    expect(find.byKey(const Key('verdict')), findsNothing);
  });

  testWidgets('clickbait example is classified FAKE-like', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Clickbait style'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('analyze')));
    await tester.tap(find.byKey(const Key('analyze')));
    await tester.pumpAndSettle();
    expect(find.text('Looks like FAKE news'), findsOneWidget);
    expect(find.text('Words pushing toward FAKE'), findsOneWidget);
  });

  testWidgets('wire-service example is classified REAL-like', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Wire-service style'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('analyze')));
    await tester.tap(find.byKey(const Key('analyze')));
    await tester.pumpAndSettle();
    expect(find.text('Looks like REAL news'), findsOneWidget);
  });

  testWidgets('typed headline only works and warns it is short', (tester) async {
    await pumpApp(tester);
    await tester.enterText(find.byKey(const Key('headline')), 'Senate passes budget bill');
    await tester.ensureVisible(find.byKey(const Key('analyze')));
    await tester.tap(find.byKey(const Key('analyze')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('verdict')), findsOneWidget);
    expect(find.textContaining('short inputs give less reliable results'), findsOneWidget);
  });
}
