// ignore_for_file: deprecated_member_use
import 'dart:io';

import 'package:fake_news_detector/analysis.dart';
import 'package:fake_news_detector/classifier.dart';
import 'package:fake_news_detector/history.dart';
import 'package:fake_news_detector/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  final model = FakeNewsClassifier.fromJsonString(File('assets/model.json').readAsStringSync());
  late HistoryStore history;

  const portTitle = 'Port workers end strike after agreeing pay deal';
  const portBody = 'Dock workers returned to work on Thursday after union leaders accepted a revised pay '
      'offer, ending a nine-day strike that had disrupted shipping, the port authority said. The agreement '
      'raises wages by 6 percent this year, according to a statement from the union.';

  Future<(String, String)> fakeFetcher(String url) async {
    if (url.contains('broken')) throw const ArticleFetchException('The site answered with error 404.');
    return (portTitle, portBody);
  }

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    history = HistoryStore();
    await history.load();
  });

  Future<void> pumpApp(WidgetTester tester, {Brightness brightness = Brightness.light}) async {
    tester.view.physicalSize = const Size(1170, 2532);
    tester.view.devicePixelRatio = 3;
    tester.platformDispatcher.platformBrightnessTestValue = brightness;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
    await tester.pumpWidget(FakeNewsApp(classifier: Future.value(model), history: history, fetcher: fakeFetcher));
    await tester.pumpAndSettle();
  }

  Future<void> tapKey(WidgetTester tester, String key) async {
    await tester.ensureVisible(find.byKey(Key(key)));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(Key(key)));
    await tester.pumpAndSettle();
  }

  testWidgets('empty input shows a message, not a result', (tester) async {
    await pumpApp(tester);
    expect(find.text('Fake News Detector'), findsOneWidget);
    await tapKey(tester, 'analyze');
    expect(find.text('Please enter a headline and/or article text.'), findsOneWidget);
    expect(find.byKey(const Key('verdict')), findsNothing);
  });

  testWidgets('clickbait example: FAKE verdict, writing checks, highlights, saved to history', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Clickbait style'));
    await tester.pumpAndSettle();
    await tapKey(tester, 'analyze');
    expect(find.text('Looks like FAKE news'), findsOneWidget);
    expect(find.text('Writing checks'), findsOneWidget);
    expect(find.text('Sensational language'), findsOneWidget);
    expect(find.text('Article with highlights'), findsOneWidget);
    expect(find.byKey(const Key('share')), findsOneWidget);
    expect(history.entries, hasLength(1));
    expect(history.entries.first.isFake, isTrue);
  });

  testWidgets('checking a link reads the article and shows the result', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Check a link'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('url')), 'https://example.com/port-strike');
    await tapKey(tester, 'analyze_link');
    expect(find.text('Looks like REAL news'), findsOneWidget);
    expect(history.entries.first.url, 'https://example.com/port-strike');
  });

  testWidgets('a broken link shows the error', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Check a link'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('url')), 'https://example.com/broken');
    await tapKey(tester, 'analyze_link');
    expect(find.text('The site answered with error 404.'), findsOneWidget);
    expect(find.byKey(const Key('verdict')), findsNothing);
  });

  testWidgets('history lists checks, opens details and can be cleared', (tester) async {
    await history.add(title: portTitle, body: portBody, url: '', isFake: false, confidence: 0.99);
    await pumpApp(tester);
    await tester.tap(find.text('History'));
    await tester.pumpAndSettle();
    expect(find.text(portTitle), findsOneWidget);
    await tester.tap(find.text(portTitle));
    await tester.pumpAndSettle();
    expect(find.text('Looks like REAL news'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Clear history'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Clear'));
    await tester.pumpAndSettle();
    expect(find.text('No checks yet'), findsOneWidget);
    expect(history.entries, isEmpty);
  });

  testWidgets('history survives a restart', (tester) async {
    await history.add(title: 'Saved check', body: 'Some text here', url: '', isFake: true, confidence: 0.8);
    final reloaded = HistoryStore();
    await reloaded.load();
    expect(reloaded.entries.single.title, 'Saved check');
  });

  testWidgets('no accuracy figures are shown anywhere', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Clickbait style'));
    await tester.pumpAndSettle();
    await tapKey(tester, 'analyze');
    await tester.tap(find.text('About'));
    await tester.pumpAndSettle();
    expect(find.textContaining(RegExp('accuracy|F1', caseSensitive: false), skipOffstage: false), findsNothing);
  });

  testWidgets('dark mode renders the result', (tester) async {
    await pumpApp(tester, brightness: Brightness.dark);
    await tester.tap(find.text('Wire-service style'));
    await tester.pumpAndSettle();
    await tapKey(tester, 'analyze');
    expect(find.text('Looks like REAL news'), findsOneWidget);
  });
}
