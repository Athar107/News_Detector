import 'package:flutter/foundation.dart';
// The classic Material import keeps the app building on Flutter 3.27+; newer Flutter
// suggests package:material_ui instead.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'classifier.dart';

void main() => runApp(const FakeNewsApp());

const _indigo = Color(0xFF4F46E5);
const _fakeColor = Color(0xFFDC2626);
const _realColor = Color(0xFF16A34A);

const examples = <String, (String, String)>{
  'Wire-service style': (
    'Central bank holds rates steady as inflation cools',
    'The central bank left its benchmark interest rate unchanged on Wednesday, saying inflation '
        'had eased for a third straight month while hiring remained solid. Policymakers voted 9-1 to '
        'keep the rate in its current range, the bank said in a statement after a two-day meeting. '
        'Officials said they would watch incoming data on wages and consumer spending before deciding '
        'whether further changes were needed later in the year.',
  ),
  'Clickbait style': (
    'BREAKING: Leaked video EXPOSES what the elites are hiding from you',
    "You won't believe what just got leaked! This shocking video shows exactly what the mainstream "
        'media refuses to tell you. Watch it before they take it down! Everyone is sharing this and the '
        'establishment is furious. Wake up, people, this is the truth they never wanted you to see. '
        'Read more and share this everywhere right now before it disappears!',
  ),
};

Future<FakeNewsClassifier> loadClassifier() async {
  final json = await rootBundle.loadString('assets/model.json');
  return compute(FakeNewsClassifier.fromJsonString, json);
}

class FakeNewsApp extends StatelessWidget {
  const FakeNewsApp({super.key, this.classifier});

  /// Injected in tests; otherwise loaded from assets/model.json.
  final Future<FakeNewsClassifier>? classifier;

  @override
  Widget build(BuildContext context) {
    final scheme = ColorScheme.fromSeed(seedColor: _indigo, primary: _indigo);
    return MaterialApp(
      title: 'Fake News Detector',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: scheme,
        useMaterial3: true,
        scaffoldBackgroundColor: const Color(0xFFF8FAFC),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(14)),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(14),
            borderSide: const BorderSide(color: Color(0xFFE2E8F0)),
          ),
        ),
      ),
      home: HomePage(classifier: classifier ?? loadClassifier()),
    );
  }
}

class HomePage extends StatefulWidget {
  const HomePage({super.key, required this.classifier});

  final Future<FakeNewsClassifier> classifier;

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  final _title = TextEditingController();
  final _body = TextEditingController();
  final _scroll = ScrollController();
  final _resultKey = GlobalKey();
  Prediction? _result;
  String? _error;

  @override
  void initState() {
    super.initState();
    _title.addListener(_onEdit);
    _body.addListener(_onEdit);
  }

  void _onEdit() => setState(() {});

  @override
  void dispose() {
    _title.dispose();
    _body.dispose();
    _scroll.dispose();
    super.dispose();
  }

  int get _wordCount =>
      '${_title.text} ${_body.text}'.trim().split(RegExp(r'\s+')).where((w) => w.isNotEmpty).length;

  void _analyze(FakeNewsClassifier model) {
    FocusScope.of(context).unfocus();
    try {
      final r = model.predict(_title.text, _body.text);
      setState(() {
        _result = r;
        _error = null;
      });
      WidgetsBinding.instance.addPostFrameCallback((_) {
        final ctx = _resultKey.currentContext;
        if (ctx != null) {
          Scrollable.ensureVisible(ctx, duration: const Duration(milliseconds: 400), curve: Curves.easeOut);
        }
      });
    } on ArgumentError catch (e) {
      setState(() {
        _result = null;
        _error = e.message as String;
      });
    }
  }

  void _useExample(String name) {
    final (t, b) = examples[name]!;
    _title.text = t;
    _body.text = b;
    setState(() => _result = null);
  }

  void _clear() {
    _title.clear();
    _body.clear();
    setState(() {
      _result = null;
      _error = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: FutureBuilder<FakeNewsClassifier>(
        future: widget.classifier,
        builder: (context, snap) {
          if (snap.hasError) {
            return Center(child: Text('Could not load the model: ${snap.error}'));
          }
          if (!snap.hasData) {
            return const Center(child: CircularProgressIndicator());
          }
          final model = snap.data!;
          return SafeArea(
            child: SingleChildScrollView(
              controller: _scroll,
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 720),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _Header(model: model),
                      const SizedBox(height: 18),
                      Text('Try an example', style: Theme.of(context).textTheme.labelLarge),
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          for (final name in examples.keys)
                            ActionChip(
                              avatar: const Icon(Icons.article_outlined, size: 18),
                              label: Text(name),
                              onPressed: () => _useExample(name),
                            ),
                        ],
                      ),
                      const SizedBox(height: 16),
                      TextField(
                        key: const Key('headline'),
                        controller: _title,
                        textInputAction: TextInputAction.next,
                        decoration: const InputDecoration(
                          labelText: 'Headline',
                          hintText: 'e.g. Senate passes new budget bill',
                          prefixIcon: Icon(Icons.title),
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        key: const Key('article'),
                        controller: _body,
                        minLines: 6,
                        maxLines: 12,
                        decoration: const InputDecoration(
                          labelText: 'Article text',
                          hintText: 'Paste the article here…',
                          alignLabelWithHint: true,
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.only(top: 6, left: 4),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                '$_wordCount words · longer articles give more reliable results',
                                style: Theme.of(context).textTheme.bodySmall?.copyWith(color: Colors.blueGrey),
                              ),
                            ),
                            if (_title.text.isNotEmpty || _body.text.isNotEmpty)
                              TextButton.icon(
                                onPressed: _clear,
                                icon: const Icon(Icons.clear, size: 18),
                                label: const Text('Clear'),
                              ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 10),
                      FilledButton.icon(
                        key: const Key('analyze'),
                        onPressed: () => _analyze(model),
                        icon: const Icon(Icons.search),
                        label: const Padding(
                          padding: EdgeInsets.symmetric(vertical: 14),
                          child: Text('Analyze article', style: TextStyle(fontSize: 16)),
                        ),
                        style: FilledButton.styleFrom(
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                        ),
                      ),
                      if (_error != null)
                        Padding(
                          padding: const EdgeInsets.only(top: 14),
                          child: _InfoBanner(icon: Icons.info_outline, text: _error!, color: Colors.orange),
                        ),
                      AnimatedSwitcher(
                        duration: const Duration(milliseconds: 300),
                        child: _result == null
                            ? const SizedBox.shrink()
                            : Padding(
                                key: _resultKey,
                                padding: const EdgeInsets.only(top: 18),
                                child: ResultCard(result: _result!),
                              ),
                      ),
                      const SizedBox(height: 16),
                      _HowItWorks(model: model),
                      const SizedBox(height: 12),
                      _InfoBanner(icon: Icons.warning_amber_rounded, text: model.disclaimer, color: Colors.blueGrey),
                    ],
                  ),
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.model});

  final FakeNewsClassifier model;

  @override
  Widget build(BuildContext context) {
    Widget chip(IconData icon, String text) => Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
          decoration: BoxDecoration(
            color: Colors.white.withValues(alpha: 0.16),
            borderRadius: BorderRadius.circular(999),
            border: Border.all(color: Colors.white.withValues(alpha: 0.3)),
          ),
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            Icon(icon, size: 14, color: Colors.white),
            const SizedBox(width: 5),
            Text(text, style: const TextStyle(color: Colors.white, fontSize: 12)),
          ]),
        );
    return Container(
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(22),
        gradient: const LinearGradient(
          colors: [Color(0xFF1E3A8A), _indigo, Color(0xFF7C3AED)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        boxShadow: [BoxShadow(color: _indigo.withValues(alpha: 0.3), blurRadius: 24, offset: const Offset(0, 10))],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(children: [
            Icon(Icons.newspaper_rounded, color: Colors.white, size: 30),
            SizedBox(width: 10),
            Flexible(
              child: Text('Fake News Detector',
                  style: TextStyle(color: Colors.white, fontSize: 24, fontWeight: FontWeight.w800)),
            ),
          ]),
          const SizedBox(height: 8),
          Text(
            'Paste a headline and article. The model checks whether the writing looks more like '
            'the real or the fake news it learned from.',
            style: TextStyle(color: Colors.white.withValues(alpha: 0.92), height: 1.35),
          ),
          const SizedBox(height: 14),
          Wrap(spacing: 8, runSpacing: 8, children: [
            chip(Icons.memory, model.modelName),
            chip(Icons.verified_outlined, 'Accuracy ${(model.testAccuracy * 100).toStringAsFixed(1)}%'),
            chip(Icons.wifi_off, 'Works offline'),
          ]),
        ],
      ),
    );
  }
}

String formatPercent(double p) {
  if (p >= 0.999) return '>99.9%';
  if (p <= 0.001) return '<0.1%';
  return '${(p * 100).toStringAsFixed(1)}%';
}

class ResultCard extends StatelessWidget {
  const ResultCard({super.key, required this.result});

  final Prediction result;

  @override
  Widget build(BuildContext context) {
    final fake = result.isFake;
    final color = fake ? _fakeColor : _realColor;
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: fake ? const Color(0xFFFEF2F2) : const Color(0xFFF0FDF4),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: fake ? const Color(0xFFFECACA) : const Color(0xFFBBF7D0)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(children: [
            Icon(fake ? Icons.report_rounded : Icons.verified_rounded, color: color, size: 30),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                fake ? 'Looks like FAKE news' : 'Looks like REAL news',
                key: const Key('verdict'),
                style: theme.textTheme.titleLarge?.copyWith(color: color, fontWeight: FontWeight.w800),
              ),
            ),
          ]),
          const SizedBox(height: 6),
          Text(
            'The writing resembles ${fake ? 'fake' : 'real'} articles in the training data. '
            'This is a pattern match, not a fact-check.',
            style: theme.textTheme.bodyMedium?.copyWith(color: const Color(0xFF475569)),
          ),
          const SizedBox(height: 18),
          _Meter(value: result.fakeProbability),
          const SizedBox(height: 14),
          Text.rich(TextSpan(children: [
            const TextSpan(text: 'Model confidence: '),
            TextSpan(
              text: '${formatPercent(result.confidence)} ${result.label}-like',
              style: const TextStyle(fontWeight: FontWeight.w700),
            ),
          ])),
          if (result.isShort)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: _InfoBanner(
                icon: Icons.short_text,
                text: 'Only ${result.wordCount} words. The model was trained on full articles, '
                    'so short inputs give less reliable results.',
                color: Colors.orange,
              ),
            ),
          if (result.fakeWords.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text('Words pushing toward FAKE', style: theme.textTheme.labelLarge),
            const SizedBox(height: 6),
            _WordChips(words: result.fakeWords, bg: const Color(0xFFFEE2E2), fg: const Color(0xFF991B1B)),
          ],
          if (result.realWords.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text('Words pushing toward REAL', style: theme.textTheme.labelLarge),
            const SizedBox(height: 6),
            _WordChips(words: result.realWords, bg: const Color(0xFFDCFCE7), fg: const Color(0xFF166534)),
          ],
        ],
      ),
    );
  }
}

class _Meter extends StatelessWidget {
  const _Meter({required this.value});

  final double value;

  @override
  Widget build(BuildContext context) {
    final labelStyle = Theme.of(context).textTheme.bodySmall?.copyWith(color: Colors.blueGrey);
    return Column(children: [
      LayoutBuilder(builder: (context, c) {
        final x = (value.clamp(0.0, 1.0)) * c.maxWidth;
        return SizedBox(
          height: 24,
          child: Stack(clipBehavior: Clip.none, children: [
            Positioned(
              left: 0,
              right: 0,
              top: 5,
              child: Container(
                height: 14,
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(999),
                  gradient: const LinearGradient(
                    colors: [Color(0xFF22C55E), Color(0xFFFACC15), Color(0xFFEF4444)],
                  ),
                ),
              ),
            ),
            Positioned(
              left: (x - 3).clamp(0.0, c.maxWidth - 6),
              top: 0,
              child: Container(
                width: 6,
                height: 24,
                decoration: BoxDecoration(
                  color: const Color(0xFF0F172A),
                  borderRadius: BorderRadius.circular(3),
                  border: Border.all(color: Colors.white, width: 2),
                ),
              ),
            ),
          ]),
        );
      }),
      const SizedBox(height: 4),
      Row(children: [
        Expanded(child: Text('REAL-like', style: labelStyle, overflow: TextOverflow.ellipsis)),
        Expanded(
          child: Text('uncertain', style: labelStyle, textAlign: TextAlign.center, overflow: TextOverflow.ellipsis),
        ),
        Expanded(
          child: Text('FAKE-like', style: labelStyle, textAlign: TextAlign.end, overflow: TextOverflow.ellipsis),
        ),
      ]),
    ]);
  }
}

class _WordChips extends StatelessWidget {
  const _WordChips({required this.words, required this.bg, required this.fg});

  final List<WordWeight> words;
  final Color bg;
  final Color fg;

  @override
  Widget build(BuildContext context) => Wrap(
        spacing: 6,
        runSpacing: 6,
        children: [
          for (final w in words)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(8)),
              child: Text(w.word, style: TextStyle(color: fg, fontFamily: 'monospace', fontSize: 13)),
            ),
        ],
      );
}

class _InfoBanner extends StatelessWidget {
  const _InfoBanner({required this.icon, required this.text, required this.color});

  final IconData icon;
  final String text;
  final MaterialColor color;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: color.shade50,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: color.shade100),
        ),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icon, size: 20, color: color.shade700),
          const SizedBox(width: 10),
          Expanded(child: Text(text, style: TextStyle(color: color.shade900, fontSize: 13, height: 1.35))),
        ]),
      );
}

class _HowItWorks extends StatelessWidget {
  const _HowItWorks({required this.model});

  final FakeNewsClassifier model;

  @override
  Widget build(BuildContext context) => Card(
        elevation: 0,
        color: Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: Color(0xFFE2E8F0)),
        ),
        clipBehavior: Clip.antiAlias,
        child: ExpansionTile(
          leading: const Icon(Icons.help_outline),
          title: const Text('How does this work?'),
          childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
          expandedCrossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '• The text is cleaned and turned into TF-IDF word and two-word-phrase features.\n'
              '• ${model.modelName} was picked automatically as the best model on validation data '
              '(test accuracy ${(model.testAccuracy * 100).toStringAsFixed(1)}%).\n'
              '• Everything runs on your phone. No text is sent anywhere.\n'
              '• The model learned from ${model.trainingArticles} US politics and world news articles '
              '(2015–2017). It learns writing style, so it can be wrong on other topics, newer news or '
              'other languages.',
              style: const TextStyle(height: 1.5),
            ),
          ],
        ),
      );
}
