// ignore_for_file: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'analysis.dart';
import 'classifier.dart';
import 'history.dart';
import 'result_view.dart';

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

enum InputMode { text, link }

/// Signature of the link reader, replaceable in tests.
typedef ArticleFetcher = Future<(String, String)> Function(String url);

class CheckPage extends StatefulWidget {
  const CheckPage({super.key, required this.model, required this.history, this.fetcher = fetchArticle});

  final FakeNewsClassifier model;
  final HistoryStore history;
  final ArticleFetcher fetcher;

  @override
  State<CheckPage> createState() => _CheckPageState();
}

class _CheckPageState extends State<CheckPage> {
  final _title = TextEditingController();
  final _body = TextEditingController();
  final _url = TextEditingController();
  final _resultKey = GlobalKey();
  InputMode _mode = InputMode.text;
  Analysis? _analysis;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    for (final c in [_title, _body, _url]) {
      c.addListener(() => setState(() {}));
    }
  }

  @override
  void dispose() {
    _title.dispose();
    _body.dispose();
    _url.dispose();
    super.dispose();
  }

  int get _wordCount =>
      '${_title.text} ${_body.text}'.trim().split(RegExp(r'\s+')).where((w) => w.isNotEmpty).length;

  void _show(Analysis a) {
    setState(() {
      _analysis = a;
      _error = null;
    });
    widget.history.add(
      title: a.title,
      body: a.body,
      url: a.url,
      isFake: a.prediction.isFake,
      confidence: a.prediction.confidence,
    );
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final ctx = _resultKey.currentContext;
      if (ctx != null) {
        Scrollable.ensureVisible(ctx, duration: const Duration(milliseconds: 450), curve: Curves.easeOutCubic);
      }
    });
  }

  void _analyzeText() {
    FocusScope.of(context).unfocus();
    try {
      _show(Analysis.run(widget.model, _title.text, _body.text));
    } on ArgumentError catch (e) {
      setState(() {
        _analysis = null;
        _error = e.message as String;
      });
    }
  }

  Future<void> _analyzeLink() async {
    FocusScope.of(context).unfocus();
    if (_url.text.trim().isEmpty) {
      setState(() => _error = 'Please enter a link.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final (t, b) = await widget.fetcher(_url.text);
      _title.text = t;
      _body.text = b;
      _show(Analysis.run(widget.model, t, b, url: _url.text.trim()));
    } on ArticleFetchException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _paste(TextEditingController c) async {
    final data = await Clipboard.getData(Clipboard.kTextPlain);
    if (data?.text != null && data!.text!.isNotEmpty) c.text = data.text!;
  }

  void _clear() {
    _title.clear();
    _body.clear();
    _url.clear();
    setState(() {
      _analysis = null;
      _error = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final pal = Palette.of(context);
    return CustomScrollView(slivers: [
      SliverToBoxAdapter(child: _Header()),
      SliverPadding(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        sliver: SliverToBoxAdapter(
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 720),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                SegmentedButton<InputMode>(
                  segments: const [
                    ButtonSegment(value: InputMode.text, icon: Icon(Icons.notes_rounded), label: Text('Paste article')),
                    ButtonSegment(value: InputMode.link, icon: Icon(Icons.link_rounded), label: Text('Check a link')),
                  ],
                  selected: {_mode},
                  onSelectionChanged: (s) => setState(() {
                    _mode = s.first;
                    _error = null;
                  }),
                ),
                const SizedBox(height: 16),
                if (_mode == InputMode.text) ...[
                  Wrap(spacing: 8, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
                    Text('Try:', style: theme.textTheme.labelLarge?.copyWith(color: pal.muted)),
                    for (final name in examples.keys)
                      ActionChip(
                        avatar: const Icon(Icons.article_outlined, size: 18),
                        label: Text(name),
                        onPressed: () {
                          final (t, b) = examples[name]!;
                          _title.text = t;
                          _body.text = b;
                          setState(() => _analysis = null);
                        },
                      ),
                  ]),
                  const SizedBox(height: 14),
                  TextField(
                    key: const Key('headline'),
                    controller: _title,
                    textInputAction: TextInputAction.next,
                    decoration: InputDecoration(
                      labelText: 'Headline',
                      hintText: 'e.g. Senate passes new budget bill',
                      prefixIcon: const Icon(Icons.title_rounded),
                      suffixIcon: IconButton(
                        tooltip: 'Paste',
                        icon: const Icon(Icons.content_paste_rounded),
                        onPressed: () => _paste(_title),
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    key: const Key('article'),
                    controller: _body,
                    minLines: 6,
                    maxLines: 12,
                    decoration: InputDecoration(
                      labelText: 'Article text',
                      hintText: 'Paste the full article here\u2026',
                      alignLabelWithHint: true,
                      suffixIcon: Padding(
                        padding: const EdgeInsets.only(bottom: 100),
                        child: IconButton(
                          tooltip: 'Paste',
                          icon: const Icon(Icons.content_paste_rounded),
                          onPressed: () => _paste(_body),
                        ),
                      ),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.only(top: 6, left: 4),
                    child: Row(children: [
                      Expanded(
                        child: Text('$_wordCount words \u00b7 full articles work best',
                            style: theme.textTheme.bodySmall?.copyWith(color: pal.muted)),
                      ),
                      if (_title.text.isNotEmpty || _body.text.isNotEmpty)
                        TextButton.icon(
                          onPressed: _clear,
                          icon: const Icon(Icons.close_rounded, size: 18),
                          label: const Text('Clear'),
                        ),
                    ]),
                  ),
                  const SizedBox(height: 8),
                  _PrimaryButton(
                    key: const Key('analyze'),
                    icon: Icons.search_rounded,
                    label: 'Analyze article',
                    onPressed: _analyzeText,
                  ),
                ] else ...[
                  TextField(
                    key: const Key('url'),
                    controller: _url,
                    keyboardType: TextInputType.url,
                    textInputAction: TextInputAction.go,
                    onSubmitted: (_) => _analyzeLink(),
                    decoration: InputDecoration(
                      labelText: 'Article link',
                      hintText: 'https://www.example.com/news/story',
                      prefixIcon: const Icon(Icons.link_rounded),
                      suffixIcon: IconButton(
                        tooltip: 'Paste',
                        icon: const Icon(Icons.content_paste_rounded),
                        onPressed: () => _paste(_url),
                      ),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(4, 8, 4, 12),
                    child: Text(
                      'The page is downloaded and its headline and text are analyzed on your phone. '
                      'Some sites block this; if so, paste the text instead.',
                      style: theme.textTheme.bodySmall?.copyWith(color: pal.muted),
                    ),
                  ),
                  _PrimaryButton(
                    key: const Key('analyze_link'),
                    icon: Icons.travel_explore_rounded,
                    label: _busy ? 'Reading article\u2026' : 'Read & analyze',
                    busy: _busy,
                    onPressed: _busy ? null : _analyzeLink,
                  ),
                ],
                if (_error != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 14),
                    child: InfoBanner(icon: Icons.info_outline_rounded, text: _error!),
                  ),
                AnimatedSwitcher(
                  duration: const Duration(milliseconds: 300),
                  child: _analysis == null
                      ? const SizedBox.shrink()
                      : Padding(
                          key: _resultKey,
                          padding: const EdgeInsets.only(top: 20),
                          child: AnalysisView(analysis: _analysis!, disclaimer: widget.model.disclaimer),
                        ),
                ),
                const SizedBox(height: 18),
                Text(
                  widget.model.disclaimer,
                  textAlign: TextAlign.center,
                  style: theme.textTheme.bodySmall?.copyWith(color: pal.muted),
                ),
              ]),
            ),
          ),
        ),
      ),
    ]);
  }
}

class _PrimaryButton extends StatelessWidget {
  const _PrimaryButton({super.key, required this.icon, required this.label, required this.onPressed, this.busy = false});

  final IconData icon;
  final String label;
  final VoidCallback? onPressed;
  final bool busy;

  @override
  Widget build(BuildContext context) => FilledButton.icon(
        onPressed: onPressed,
        icon: busy
            ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
            : Icon(icon),
        label: Padding(
          padding: const EdgeInsets.symmetric(vertical: 14),
          child: Text(label, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
        ),
        style: FilledButton.styleFrom(shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
      );
}

class _Header extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    Widget badge(IconData icon, String text) => Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
          decoration: BoxDecoration(
            color: Colors.white.withValues(alpha: 0.14),
            borderRadius: BorderRadius.circular(999),
            border: Border.all(color: Colors.white.withValues(alpha: 0.28)),
          ),
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            Icon(icon, size: 14, color: Colors.white),
            const SizedBox(width: 5),
            Text(text, style: const TextStyle(color: Colors.white, fontSize: 12)),
          ]),
        );
    return Container(
      padding: EdgeInsets.fromLTRB(20, MediaQuery.paddingOf(context).top + 18, 20, 22),
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          colors: [Color(0xFF0F172A), Color(0xFF1E3A8A), brandIndigo],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.vertical(bottom: Radius.circular(26)),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.14),
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: Colors.white.withValues(alpha: 0.25)),
            ),
            child: const Icon(Icons.newspaper_rounded, color: Colors.white),
          ),
          const SizedBox(width: 12),
          const Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Fake News Detector',
                  style: TextStyle(color: Colors.white, fontSize: 21, fontWeight: FontWeight.w800)),
              SizedBox(height: 2),
              Text('Does this article read like real reporting?',
                  style: TextStyle(color: Color(0xDDFFFFFF), fontSize: 13.5)),
            ]),
          ),
        ]),
        const SizedBox(height: 14),
        Wrap(spacing: 8, runSpacing: 8, children: [
          badge(Icons.lock_outline_rounded, 'Private, on-device'),
          badge(Icons.lightbulb_outline_rounded, 'Explains results'),
          badge(Icons.link_rounded, 'Text or link'),
        ]),
      ]),
    );
  }
}
