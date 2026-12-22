// ignore_for_file: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import 'analysis.dart';
import 'classifier.dart';

const brandIndigo = Color(0xFF4F46E5);

class Palette {
  Palette.of(BuildContext context) : dark = Theme.of(context).brightness == Brightness.dark;
  final bool dark;

  Color get fake => dark ? const Color(0xFFF87171) : const Color(0xFFDC2626);
  Color get real => dark ? const Color(0xFF4ADE80) : const Color(0xFF16A34A);
  Color get fakeBg => dark ? const Color(0xFF3B1418) : const Color(0xFFFEF2F2);
  Color get realBg => dark ? const Color(0xFF0F2E1C) : const Color(0xFFF0FDF4);
  Color get fakeBorder => dark ? const Color(0xFF7F1D1D) : const Color(0xFFFECACA);
  Color get realBorder => dark ? const Color(0xFF14532D) : const Color(0xFFBBF7D0);
  Color get fakeChip => dark ? const Color(0xFF5B1A1F) : const Color(0xFFFEE2E2);
  Color get realChip => dark ? const Color(0xFF134027) : const Color(0xFFDCFCE7);
  Color get fakeChipText => dark ? const Color(0xFFFECACA) : const Color(0xFF991B1B);
  Color get realChipText => dark ? const Color(0xFFBBF7D0) : const Color(0xFF166534);
  Color get warn => dark ? const Color(0xFFFBBF24) : const Color(0xFFB45309);
  Color get warnBg => dark ? const Color(0xFF3A2A0A) : const Color(0xFFFEF3C7);
  Color get okBg => dark ? const Color(0xFF134027) : const Color(0xFFDCFCE7);
  Color get muted => dark ? const Color(0xFF94A3B8) : const Color(0xFF64748B);
  Color get cardBorder => dark ? const Color(0xFF334155) : const Color(0xFFE2E8F0);
}

/// Everything shown for one analyzed article.
class Analysis {
  Analysis({required this.title, required this.body, required this.url, required this.prediction,
      required this.signals, required this.highlights});

  factory Analysis.run(FakeNewsClassifier model, String title, String body, {String url = ''}) => Analysis(
        title: title,
        body: body,
        url: url,
        prediction: model.predict(title, body),
        signals: writingSignals(title, body),
        highlights: wordHighlights(model, title, body),
      );

  final String title;
  final String body;
  final String url;
  final Prediction prediction;
  final List<WritingSignal> signals;
  final List<(String, double)> highlights;
}

class SectionCard extends StatelessWidget {
  const SectionCard({super.key, required this.title, required this.child, this.trailing, this.icon});

  final String title;
  final Widget child;
  final Widget? trailing;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final pal = Palette.of(context);
    return Container(
      margin: const EdgeInsets.only(top: 14),
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: pal.cardBorder),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          if (icon != null) ...[Icon(icon, size: 20, color: brandIndigo), const SizedBox(width: 8)],
          Expanded(child: Text(title, style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700))),
          if (trailing != null) trailing!,
        ]),
        const SizedBox(height: 10),
        child,
      ]),
    );
  }
}

class AnalysisView extends StatelessWidget {
  const AnalysisView({super.key, required this.analysis, required this.disclaimer});

  final Analysis analysis;
  final String disclaimer;

  Future<void> _share(BuildContext context) async {
    final report = buildReport(
      title: analysis.title,
      text: analysis.body,
      result: analysis.prediction,
      signals: analysis.signals,
      disclaimer: disclaimer,
      sourceUrl: analysis.url,
    );
    final box = context.findRenderObject() as RenderBox?;
    await SharePlus.instance.share(ShareParams(
      text: report,
      subject: 'News check: ${analysis.prediction.isFake ? 'FAKE-like' : 'REAL-like'}',
      sharePositionOrigin: box == null ? null : box.localToGlobal(Offset.zero) & box.size,
    ));
  }

  @override
  Widget build(BuildContext context) {
    final p = analysis.prediction;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      VerdictCard(prediction: p),
      if (p.isShort)
        Padding(
          padding: const EdgeInsets.only(top: 12),
          child: InfoBanner(
            icon: Icons.short_text_rounded,
            text: 'Only ${p.wordCount} words. Full articles give the most reliable results.',
          ),
        ),
      SignalsCard(signals: analysis.signals),
      HighlightsCard(pieces: analysis.highlights),
      const SizedBox(height: 14),
      OutlinedButton.icon(
        key: const Key('share'),
        onPressed: () => _share(context),
        icon: const Icon(Icons.ios_share_rounded),
        label: const Padding(padding: EdgeInsets.symmetric(vertical: 12), child: Text('Share report')),
        style: OutlinedButton.styleFrom(shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
      ),
    ]);
  }
}

class VerdictCard extends StatelessWidget {
  const VerdictCard({super.key, required this.prediction});

  final Prediction prediction;

  @override
  Widget build(BuildContext context) {
    final pal = Palette.of(context);
    final fake = prediction.isFake;
    final color = fake ? pal.fake : pal.real;
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: fake ? pal.fakeBg : pal.realBg,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: fake ? pal.fakeBorder : pal.realBorder),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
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
          'The writing resembles ${fake ? 'fake' : 'real'} news articles. This is a pattern check, not a fact-check.',
          style: theme.textTheme.bodyMedium?.copyWith(color: pal.muted),
        ),
        const SizedBox(height: 16),
        Meter(value: prediction.fakeProbability),
        const SizedBox(height: 12),
        Text.rich(TextSpan(children: [
          const TextSpan(text: 'Confidence: '),
          TextSpan(text: formatPercent(prediction.confidence), style: const TextStyle(fontWeight: FontWeight.w800)),
        ])),
        if (prediction.fakeWords.isNotEmpty) ...[
          const SizedBox(height: 14),
          Text('Words pointing to FAKE', style: theme.textTheme.labelLarge),
          const SizedBox(height: 6),
          WordChips(words: prediction.fakeWords, bg: pal.fakeChip, fg: pal.fakeChipText),
        ],
        if (prediction.realWords.isNotEmpty) ...[
          const SizedBox(height: 10),
          Text('Words pointing to REAL', style: theme.textTheme.labelLarge),
          const SizedBox(height: 6),
          WordChips(words: prediction.realWords, bg: pal.realChip, fg: pal.realChipText),
        ],
      ]),
    );
  }
}

class Meter extends StatelessWidget {
  const Meter({super.key, required this.value});

  final double value;

  @override
  Widget build(BuildContext context) {
    final labelStyle = Theme.of(context).textTheme.bodySmall?.copyWith(color: Palette.of(context).muted);
    return Column(children: [
      LayoutBuilder(builder: (context, c) {
        final x = value.clamp(0.0, 1.0) * c.maxWidth;
        return SizedBox(
          height: 24,
          child: Stack(clipBehavior: Clip.none, children: [
            Positioned(
              left: 0,
              right: 0,
              top: 6,
              child: Container(
                height: 12,
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(999),
                  gradient: const LinearGradient(colors: [Color(0xFF22C55E), Color(0xFFFACC15), Color(0xFFEF4444)]),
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
        Expanded(child: Text('uncertain', style: labelStyle, textAlign: TextAlign.center, overflow: TextOverflow.ellipsis)),
        Expanded(child: Text('FAKE-like', style: labelStyle, textAlign: TextAlign.end, overflow: TextOverflow.ellipsis)),
      ]),
    ]);
  }
}

class WordChips extends StatelessWidget {
  const WordChips({super.key, required this.words, required this.bg, required this.fg});

  final List<WordWeight> words;
  final Color bg;
  final Color fg;

  @override
  Widget build(BuildContext context) => Wrap(spacing: 6, runSpacing: 6, children: [
        for (final w in words)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(8)),
            child: Text(w.word, style: TextStyle(color: fg, fontSize: 13, fontWeight: FontWeight.w500)),
          ),
      ]);
}

class SignalsCard extends StatelessWidget {
  const SignalsCard({super.key, required this.signals});

  final List<WritingSignal> signals;

  @override
  Widget build(BuildContext context) {
    final pal = Palette.of(context);
    final warn = signals.where((s) => s.warn).length;
    return SectionCard(
      title: 'Writing checks',
      icon: Icons.fact_check_outlined,
      trailing: Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
        decoration: BoxDecoration(color: warn > 0 ? pal.warnBg : pal.okBg, borderRadius: BorderRadius.circular(999)),
        child: Text(
          warn == 0 ? 'All clear' : '$warn to review',
          style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: warn > 0 ? pal.warn : pal.real),
        ),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        for (final s in signals)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 7),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Container(
                width: 26,
                height: 26,
                decoration: BoxDecoration(color: s.warn ? pal.warnBg : pal.okBg, borderRadius: BorderRadius.circular(8)),
                child: Icon(s.warn ? Icons.priority_high_rounded : Icons.check_rounded,
                    size: 16, color: s.warn ? pal.warn : pal.real),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(s.label, style: const TextStyle(fontWeight: FontWeight.w600)),
                  const SizedBox(height: 2),
                  Text(s.detail, style: TextStyle(color: pal.muted, fontSize: 13)),
                ]),
              ),
            ]),
          ),
        const SizedBox(height: 4),
        Text('Simple rule-based checks, shown alongside the verdict.',
            style: TextStyle(color: pal.muted, fontSize: 11.5)),
      ]),
    );
  }
}

class HighlightsCard extends StatelessWidget {
  const HighlightsCard({super.key, required this.pieces});

  final List<(String, double)> pieces;

  @override
  Widget build(BuildContext context) {
    final pal = Palette.of(context);
    final peak = pieces.fold<double>(0, (m, e) => e.$2.abs() > m ? e.$2.abs() : m);
    final base = Theme.of(context).textTheme.bodyMedium?.copyWith(height: 1.7);
    Widget legend(Color c, String t) => Row(mainAxisSize: MainAxisSize.min, children: [
          Container(width: 12, height: 12, decoration: BoxDecoration(color: c, borderRadius: BorderRadius.circular(3))),
          const SizedBox(width: 6),
          Text(t, style: TextStyle(fontSize: 12, color: pal.muted)),
        ]);
    return SectionCard(
      title: 'Article with highlights',
      icon: Icons.format_color_text_rounded,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Wrap(spacing: 14, runSpacing: 4, children: [
          legend(const Color(0x73EF4444), 'pushes toward FAKE'),
          legend(const Color(0x7322C55E), 'pushes toward REAL'),
        ]),
        const SizedBox(height: 10),
        ConstrainedBox(
          constraints: const BoxConstraints(maxHeight: 360),
          child: SingleChildScrollView(
            child: Text.rich(
              TextSpan(style: base, children: [
                for (final (text, w) in pieces)
                  if (peak > 0 && w.abs() / peak >= 0.2)
                    TextSpan(
                      text: text,
                      style: TextStyle(
                        backgroundColor: (w > 0 ? const Color(0xFFEF4444) : const Color(0xFF22C55E))
                            .withValues(alpha: 0.15 + 0.5 * (w.abs() / peak)),
                      ),
                    )
                  else
                    TextSpan(text: text),
              ]),
            ),
          ),
        ),
      ]),
    );
  }
}

class InfoBanner extends StatelessWidget {
  const InfoBanner({super.key, required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final pal = Palette.of(context);
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: pal.warnBg, borderRadius: BorderRadius.circular(12)),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Icon(icon, size: 20, color: pal.warn),
        const SizedBox(width: 10),
        Expanded(child: Text(text, style: const TextStyle(fontSize: 13, height: 1.35))),
      ]),
    );
  }
}
