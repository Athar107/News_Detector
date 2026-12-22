// The classic Material import keeps the app building on older Flutter versions;
// newer Flutter suggests package:material_ui instead.
// ignore_for_file: deprecated_member_use
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'about_page.dart';
import 'check_page.dart';
import 'classifier.dart';
import 'history.dart';
import 'history_page.dart';
import 'result_view.dart';

void main() => runApp(const FakeNewsApp());

Future<FakeNewsClassifier> loadClassifier() async {
  final json = await rootBundle.loadString('assets/model.json');
  return compute(FakeNewsClassifier.fromJsonString, json);
}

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

class FakeNewsApp extends StatelessWidget {
  const FakeNewsApp({super.key, this.classifier, this.history, this.fetcher});

  /// Injected in tests; otherwise loaded from assets/model.json.
  final Future<FakeNewsClassifier>? classifier;
  final HistoryStore? history;
  final ArticleFetcher? fetcher;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Fake News Detector',
      debugShowCheckedModeBanner: false,
      theme: _theme(Brightness.light),
      darkTheme: _theme(Brightness.dark),
      home: _Loader(
        classifier: classifier ?? loadClassifier(),
        history: history ?? (HistoryStore()..load()),
        fetcher: fetcher,
      ),
    );
  }
}

class _Loader extends StatelessWidget {
  const _Loader({required this.classifier, required this.history, this.fetcher});

  final Future<FakeNewsClassifier> classifier;
  final HistoryStore history;
  final ArticleFetcher? fetcher;

  @override
  Widget build(BuildContext context) => FutureBuilder<FakeNewsClassifier>(
        future: classifier,
        builder: (context, snap) {
          if (snap.hasError) {
            return Scaffold(body: Center(child: Text('Could not load the model: ${snap.error}')));
          }
          if (!snap.hasData) {
            return const Scaffold(body: Center(child: CircularProgressIndicator()));
          }
          return HomeShell(model: snap.data!, history: history, fetcher: fetcher);
        },
      );
}

class HomeShell extends StatefulWidget {
  const HomeShell({super.key, required this.model, required this.history, this.fetcher});

  final FakeNewsClassifier model;
  final HistoryStore history;
  final ArticleFetcher? fetcher;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    final pages = [
      widget.fetcher == null
          ? CheckPage(model: widget.model, history: widget.history)
          : CheckPage(model: widget.model, history: widget.history, fetcher: widget.fetcher!),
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
