// The classic Material import keeps the app building on older Flutter versions;
// newer Flutter suggests package:material_ui instead.
// ignore_for_file: deprecated_member_use
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'about_page.dart';
import 'check_page.dart';
import 'classifier.dart';
import 'factcheck.dart';
import 'history.dart';
import 'history_page.dart';
import 'intro_page.dart';
import 'result_view.dart';
import 'services.dart';
import 'settings.dart';
import 'share.dart';

void main() => runApp(const FakeNewsApp());

Future<FakeNewsClassifier> loadClassifier() async {
  final json = await rootBundle.loadString('assets/model.json');
  return compute(FakeNewsClassifier.fromJsonString, json);
}

/// Registers a callback for text shared from other apps.
typedef ShareListener = Future<void> Function(void Function(String text) onShared);

ThemeData _theme(Brightness b) {
  final dark = b == Brightness.dark;
  final scheme = ColorScheme.fromSeed(seedColor: brandIndigo, brightness: b, primary: dark ? const Color(0xFF818CF8) : brandIndigo);
  return ThemeData(
    colorScheme: scheme,
    useMaterial3: true,
    scaffoldBackgroundColor: dark ? const Color(0xFF0B1120) : const Color(0xFFF8FAFC),
    appBarTheme: AppBarTheme(
      backgroundColor: dark ? const Color(0xFF0B1120) : const Color(0xFFF8FAFC),
      surfaceTintColor: Colors.transparent,
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: dark ? const Color(0xFF111827) : Colors.white,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(14)),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: BorderSide(color: dark ? const Color(0xFF334155) : const Color(0xFFE2E8F0)),
      ),
    ),
  );
}

class FakeNewsApp extends StatefulWidget {
  const FakeNewsApp({super.key, this.classifier, this.history, this.fetcher, this.settings, this.factCheck,
      this.shareListener});

  /// The parameters are injected in tests; otherwise the real ones are used.
  final Future<FakeNewsClassifier>? classifier;
  final HistoryStore? history;
  final ArticleFetcher? fetcher;
  final SettingsStore? settings;
  final FactCheckSearch? factCheck;
  final ShareListener? shareListener;

  @override
  State<FakeNewsApp> createState() => _FakeNewsAppState();
}

class _FakeNewsAppState extends State<FakeNewsApp> {
  late final Future<FakeNewsClassifier> _classifier = widget.classifier ?? loadClassifier();
  late final HistoryStore _history = widget.history ?? (HistoryStore()..load());
  late final SettingsStore _settings = widget.settings ?? SettingsStore();
  late final Future<void> _settingsLoaded = widget.settings != null ? Future.value() : _settings.load();

  @override
  Widget build(BuildContext context) {
    return AppServices(
      settings: _settings,
      factCheck: widget.factCheck ?? (q) => searchFactChecks(q, _settings.factCheckKey),
      keyRequired: widget.factCheck == null,
      child: MaterialApp(
        title: 'Fake News Detector',
        debugShowCheckedModeBanner: false,
        theme: _theme(Brightness.light),
        darkTheme: _theme(Brightness.dark),
        home: FutureBuilder<List<Object?>>(
          future: Future.wait([_classifier, _settingsLoaded]),
          builder: (context, snap) {
            if (snap.hasError) {
              return Scaffold(body: Center(child: Text('Could not load the model: ${snap.error}')));
            }
            if (!snap.hasData) {
              return const Scaffold(body: Center(child: CircularProgressIndicator()));
            }
            return ListenableBuilder(
              listenable: _settings,
              builder: (context, _) => _settings.introSeen
                  ? HomeShell(
                      model: snap.data![0] as FakeNewsClassifier,
                      history: _history,
                      fetcher: widget.fetcher,
                      shareListener: widget.shareListener ?? ShareReceiver.listen,
                    )
                  : IntroPage(onDone: () => _settings.setIntroSeen(true)),
            );
          },
        ),
      ),
    );
  }
}

class HomeShell extends StatefulWidget {
  const HomeShell({super.key, required this.model, required this.history, this.fetcher, this.shareListener});

  final FakeNewsClassifier model;
  final HistoryStore history;
  final ArticleFetcher? fetcher;
  final ShareListener? shareListener;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  final _check = GlobalKey<CheckPageState>();
  int _tab = 0;

  @override
  void initState() {
    super.initState();
    widget.shareListener?.call(_onShared);
  }

  void _onShared(String text) {
    if (!mounted) return;
    Navigator.of(context).popUntil((r) => r.isFirst);
    setState(() => _tab = 0);
    WidgetsBinding.instance.addPostFrameCallback((_) => _check.currentState?.handleShared(text));
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      widget.fetcher == null
          ? CheckPage(key: _check, model: widget.model, history: widget.history)
          : CheckPage(key: _check, model: widget.model, history: widget.history, fetcher: widget.fetcher!),
      HistoryPage(model: widget.model, history: widget.history),
      AboutPage(model: widget.model),
    ];
    return Scaffold(
      body: IndexedStack(index: _tab, children: pages),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.search_rounded), label: 'Check'),
          NavigationDestination(icon: Icon(Icons.history_rounded), label: 'History'),
          NavigationDestination(icon: Icon(Icons.info_outline_rounded), label: 'About'),
        ],
      ),
    );
  }
}
