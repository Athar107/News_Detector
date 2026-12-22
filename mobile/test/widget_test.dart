// ignore_for_file: deprecated_member_use
import 'dart:io';

import 'package:fake_news_detector/analysis.dart';
import 'package:fake_news_detector/classifier.dart';
import 'package:fake_news_detector/factcheck.dart';
import 'package:fake_news_detector/history.dart';
import 'package:fake_news_detector/main.dart';
import 'package:fake_news_detector/settings.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  final model = FakeNewsClassifier.fromJsonString(File('assets/model.json').readAsStringSync());
  late HistoryStore history;
  late SettingsStore settings;
  void Function(String)? shareCallback;
  var factChecks = <FactCheck>[];
  FactCheckException? factCheckError;
  String? lastQuery;

  Future<List<FactCheck>> fakeFactCheck(String q) async {
    lastQuery = q;
    if (factCheckError != null) throw factCheckError!;
    return factChecks;
  }

  const portTitle = 'Port workers end strike after agreeing pay deal';
  const portBody = 'Dock workers returned to work on Thursday after union leaders accepted a revised pay '
      'offer, ending a nine-day strike that had disrupted shipping, the port authority said. The agreement '
      'raises wages by 6 percent this year, according to a statement from the union.';

  Future<(String, String)> fakeFetcher(String url) async {
    if (url.contains('broken')) throw const ArticleFetchException('The site answered with error 404.');
    return (portTitle, portBody);
  }

  setUp(() async {
    SharedPreferences.setMockInitialValues({'intro_seen_v1': true});
    history = HistoryStore();
    await history.load();
    settings = SettingsStore();
    await settings.load();
    shareCallback = null;
    factChecks = [];
    factCheckError = null;
    lastQuery = null;
  });

  Future<void> pumpApp(WidgetTester tester, {Brightness brightness = Brightness.light}) async {
    tester.view.physicalSize = const Size(1170, 2532);
    tester.view.devicePixelRatio = 3;
    tester.platformDispatcher.platformBrightnessTestValue = brightness;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
    await tester.pumpWidget(FakeNewsApp(
      classifier: Future.value(model),
      history: history,
      fetcher: fakeFetcher,
      settings: settings,
      factCheck: fakeFactCheck,
      shareListener: (cb) async => shareCallback = cb,
    ));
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
    await tester.tap(find.text('Link'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('url')), 'https://example.com/port-strike');
    await tapKey(tester, 'analyze_link');
    expect(find.text('Looks like REAL news'), findsOneWidget);
    expect(history.entries.first.url, 'https://example.com/port-strike');
  });

  testWidgets('a broken link shows the error', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Link'));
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

  testWidgets('reliability card is shown with every result', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Wire-service style'));
    await tester.pumpAndSettle();
    await tapKey(tester, 'analyze');
    expect(find.byKey(const Key('reliability')), findsOneWidget);
  });

  testWidgets('Roman Urdu gets no verdict instead of a guess', (tester) async {
    await pumpApp(tester);
    await tester.enterText(find.byKey(const Key('headline')), 'Lahore mein shadeed barish');
    await tester.enterText(
        find.byKey(const Key('article')),
        'Lahore mein kal raat se shadeed barish jari hai, kai ilaqon mein pani jama ho gaya hai. '
        'Mehkama mosmiyat ke mutabiq barish ka silsila do din tak jari rahega.');
    await tapKey(tester, 'analyze');
    expect(find.text('No verdict for this text'), findsOneWidget);
    expect(find.text('Looks like FAKE news'), findsNothing);
    expect(find.text('Writing checks'), findsNothing);
    expect(history.entries.first.noVerdict, isTrue);
  });

  testWidgets('unticking sentences shows the what-if result', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Clickbait style'));
    await tester.pumpAndSettle();
    await tapKey(tester, 'analyze');
    expect(find.text('Sentence breakdown: what if?'), findsOneWidget);
    expect(find.byKey(const Key('whatif_result')), findsNothing);
    await tapKey(tester, 'sentence_0');
    expect(find.byKey(const Key('whatif_result')), findsOneWidget);
    expect(find.textContaining('Without 1 sentence'), findsOneWidget);
    await tester.ensureVisible(find.text('Reset'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Reset'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('whatif_result')), findsNothing);
  });

  testWidgets('many headlines: summary, rows, and tap to open one', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Many'));
    await tester.pumpAndSettle();
    await tester.enterText(
        find.byKey(const Key('lines')),
        'Senate passes stopgap bill to avert government shutdown\n\n'
        'SHOCKING: Doctors HATE this one trick, share before it gets banned!\n'
        'Lahore mein shadeed barish ka silsila jari, mehkama mosmiyat ne hidayat jari kar di');
    await tapKey(tester, 'check_many');
    expect(find.text('FAKE-like'), findsWidgets);
    expect(find.text('N/A'), findsOneWidget);
    expect(find.text('REAL'), findsOneWidget);
    expect(find.text('FAKE'), findsOneWidget);
    await tester.ensureVisible(find.text('Senate passes stopgap bill to avert government shutdown'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Senate passes stopgap bill to avert government shutdown'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('verdict')), findsOneWidget);
    expect(find.text('Looks like REAL news'), findsOneWidget);
  });

  testWidgets('intro is shown the first time, then never again', (tester) async {
    await settings.setIntroSeen(false);
    await pumpApp(tester);
    expect(find.text('Check news in seconds'), findsOneWidget);
    await tester.tap(find.byKey(const Key('intro_next')));
    await tester.pumpAndSettle();
    expect(find.text('See why'), findsOneWidget);
    await tester.tap(find.byKey(const Key('intro_next')));
    await tester.pumpAndSettle();
    expect(find.text('Get started'), findsOneWidget);
    await tester.tap(find.byKey(const Key('intro_next')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('analyze')), findsOneWidget);
    expect(settings.introSeen, isTrue);
    final reloaded = SettingsStore();
    await reloaded.load();
    expect(reloaded.introSeen, isTrue);
  });

  testWidgets('intro can be skipped', (tester) async {
    await settings.setIntroSeen(false);
    await pumpApp(tester);
    await tester.tap(find.byKey(const Key('intro_skip')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('analyze')), findsOneWidget);
  });

  testWidgets('fact-check search shows ratings for the headline', (tester) async {
    factChecks = [
      const FactCheck(claim: 'Leaked video shows elites hiding the truth', claimant: '', rating: 'False',
          publisher: 'AFP Fact Check', url: 'https://factcheck.afp.com/x', title: '', date: '2024-01-02'),
    ];
    await pumpApp(tester);
    await tester.tap(find.text('Clickbait style'));
    await tester.pumpAndSettle();
    await tapKey(tester, 'analyze');
    expect(find.text('Published fact-checks'), findsOneWidget);
    await tapKey(tester, 'factcheck_search');
    expect(lastQuery, 'BREAKING: Leaked video EXPOSES what the elites are hiding from you');
    expect(find.text('False'), findsOneWidget);
    expect(find.text('AFP Fact Check \u00b7 2024-01-02'), findsOneWidget);
  });

  testWidgets('no fact-checks found says so honestly', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('Wire-service style'));
    await tester.pumpAndSettle();
    await tapKey(tester, 'analyze');
    await tapKey(tester, 'factcheck_search');
    expect(find.textContaining('No published fact-checks found'), findsOneWidget);
  });

  testWidgets('missing API key leads to the key dialog, which saves the key', (tester) async {
    factCheckError = const FactCheckException('Add a free Google API key.', needsKey: true);
    await pumpApp(tester);
    await tester.tap(find.text('Wire-service style'));
    await tester.pumpAndSettle();
    await tapKey(tester, 'analyze');
    await tapKey(tester, 'factcheck_search');
    expect(find.text('Add a free Google API key.'), findsOneWidget);
    await tapKey(tester, 'factcheck_settings');
    await tester.enterText(find.byKey(const Key('factcheck_key')), '  MY-KEY  ');
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();
    expect(settings.factCheckKey, 'MY-KEY');
  });

  testWidgets('text shared from another app is analyzed straight away', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('About'));
    await tester.pumpAndSettle();
    expect(shareCallback, isNotNull);
    shareCallback!('SHOCKING: You won\'t believe this!\nShare this before they delete it! Wake up, people, '
        'the mainstream media is hiding the truth from you!');
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('verdict')), findsOneWidget);
    expect(find.text('Looks like FAKE news'), findsOneWidget);
  });

  testWidgets('a shared link is read and analyzed', (tester) async {
    await pumpApp(tester);
    shareCallback!('Read this https://example.com/port-strike');
    await tester.pumpAndSettle();
    expect(find.text('Looks like REAL news'), findsOneWidget);
    expect(history.entries.first.url, 'https://example.com/port-strike');
  });

  testWidgets('About has fact-check and intro settings', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.text('About'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('settings_intro')), 200,
        scrollable: find.byType(Scrollable).last);
    expect(find.text('Not set'), findsOneWidget);
    await tapKey(tester, 'settings_intro');
    expect(find.text('Check news in seconds'), findsOneWidget);
    await tester.tap(find.byKey(const Key('intro_skip')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('settings_intro')), findsOneWidget);
  });

  testWidgets('without a key, the fact-check card offers setup and searches once the key is saved', (tester) async {
    await tester.pumpWidget(FakeNewsApp(
      classifier: Future.value(model),
      history: history,
      fetcher: fakeFetcher,
      settings: settings,
      shareListener: (cb) async {},
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Wire-service style'));
    await tester.pumpAndSettle();
    await tapKey(tester, 'analyze');
    expect(find.byKey(const Key('factcheck_setup')), findsOneWidget);
    expect(find.byKey(const Key('factcheck_search')), findsNothing);
    await tapKey(tester, 'factcheck_add_key');
    await tester.enterText(find.byKey(const Key('factcheck_key')), 'MY-KEY');
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();
    expect(settings.factCheckKey, 'MY-KEY');
    expect(find.byKey(const Key('factcheck_setup')), findsNothing);
  });
}
