// ignore_for_file: deprecated_member_use
import 'package:flutter/material.dart';

import 'result_view.dart';

class _Slide {
  const _Slide(this.icon, this.color, this.title, this.text);
  final IconData icon;
  final Color color;
  final String title;
  final String text;
}

const _slides = [
  _Slide(Icons.newspaper_rounded, brandIndigo, 'Check news in seconds',
      'Paste an article, a link or a list of headlines. Or tap Share in WhatsApp or your browser and choose '
          'Fake News Detector.'),
  _Slide(Icons.lightbulb_outline_rounded, Color(0xFFD97706), 'See why',
      'Highlighted words, writing checks and a sentence-by-sentence breakdown show what drove each result, '
          'and how far you can trust it.'),
  _Slide(Icons.fact_check_outlined, Color(0xFF16A34A), 'A pattern check, not a fact-check',
      'The app judges writing style, not facts. Use \u201cSearch fact-checks\u201d to see what professional '
          'fact-checkers found, and verify important news with trusted sources.'),
];

/// Shown the first time the app opens, and from About.
class IntroPage extends StatefulWidget {
  const IntroPage({super.key, required this.onDone});

  final VoidCallback onDone;

  @override
  State<IntroPage> createState() => _IntroPageState();
}

class _IntroPageState extends State<IntroPage> {
  final _pages = PageController();
  int _index = 0;

  @override
  void dispose() {
    _pages.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final last = _index == _slides.length - 1;
    return Scaffold(
      body: SafeArea(
        child: Column(children: [
          Align(
            alignment: Alignment.centerRight,
            child: TextButton(key: const Key('intro_skip'), onPressed: widget.onDone, child: const Text('Skip')),
          ),
          Expanded(
            child: PageView(
              controller: _pages,
              onPageChanged: (i) => setState(() => _index = i),
              children: [
                for (final s in _slides)
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 32),
                    child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                      Container(
                        width: 112,
                        height: 112,
                        decoration: BoxDecoration(
                          color: s.color.withValues(alpha: 0.12),
                          borderRadius: BorderRadius.circular(32),
                        ),
                        child: Icon(s.icon, size: 56, color: s.color),
                      ),
                      const SizedBox(height: 32),
                      Text(s.title,
                          textAlign: TextAlign.center,
                          style: theme.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
                      const SizedBox(height: 14),
                      Text(s.text,
                          textAlign: TextAlign.center,
                          style: theme.textTheme.bodyLarge?.copyWith(color: Palette.of(context).muted, height: 1.5)),
                    ]),
                  ),
              ],
            ),
          ),
          Row(mainAxisAlignment: MainAxisAlignment.center, children: [
            for (var i = 0; i < _slides.length; i++)
              AnimatedContainer(
                duration: const Duration(milliseconds: 250),
                margin: const EdgeInsets.symmetric(horizontal: 4),
                width: i == _index ? 22 : 8,
                height: 8,
                decoration: BoxDecoration(
                  color: i == _index ? theme.colorScheme.primary : Palette.of(context).cardBorder,
                  borderRadius: BorderRadius.circular(99),
                ),
              ),
          ]),
          Padding(
            padding: const EdgeInsets.fromLTRB(24, 24, 24, 24),
            child: SizedBox(
              width: double.infinity,
              child: FilledButton(
                key: const Key('intro_next'),
                onPressed: last
                    ? widget.onDone
                    : () => _pages.nextPage(duration: const Duration(milliseconds: 300), curve: Curves.easeOut),
                style: FilledButton.styleFrom(shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 14),
                  child: Text(last ? 'Get started' : 'Next',
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                ),
              ),
            ),
          ),
        ]),
      ),
    );
  }
}
