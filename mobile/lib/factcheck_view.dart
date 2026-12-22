// ignore_for_file: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import 'factcheck.dart';
import 'result_view.dart';
import 'services.dart';
import 'settings.dart';

Future<void> openLink(BuildContext context, String url) async {
  final ok = await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
  if (!ok && context.mounted) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Could not open $url')));
  }
}

Future<void> showFactCheckKeyDialog(BuildContext context, SettingsStore settings) async {
  final controller = TextEditingController(text: settings.hasSavedKey ? settings.factCheckKey : '');
  await showDialog<void>(
    context: context,
    builder: (c) => AlertDialog(
      title: const Text('Fact-check settings'),
      content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('Searching published fact-checks uses Google\u2019s free Fact Check Tools API. '
            'Create an API key in Google Cloud Console, enable the Fact Check Tools API for it, '
            'and paste the key here. It is stored only on this phone.',
            style: TextStyle(fontSize: 13.5, height: 1.4)),
        TextButton.icon(
          onPressed: () => openLink(c, factCheckKeyHelpUrl),
          icon: const Icon(Icons.open_in_new_rounded, size: 18),
          label: const Text('Open Google Cloud Console'),
        ),
        TextField(
          key: const Key('factcheck_key'),
          controller: controller,
          decoration: const InputDecoration(labelText: 'Google API key'),
        ),
      ]),
      actions: [
        if (settings.hasSavedKey)
          TextButton(
            onPressed: () {
              settings.setFactCheckKey('');
              Navigator.pop(c);
            },
            child: const Text('Remove key'),
          ),
        TextButton(onPressed: () => Navigator.pop(c), child: const Text('Cancel')),
        FilledButton(
          onPressed: () {
            settings.setFactCheckKey(controller.text);
            Navigator.pop(c);
          },
          child: const Text('Save'),
        ),
      ],
    ),
  );
}

/// Search published fact-checks for the headline, on request.
class FactCheckCard extends StatefulWidget {
  const FactCheckCard({super.key, required this.query});

  final String query;

  @override
  State<FactCheckCard> createState() => _FactCheckCardState();
}

class _FactCheckCardState extends State<FactCheckCard> {
  List<FactCheck>? _results;
  FactCheckException? _error;
  bool _busy = false;

  Future<void> _search(AppServices services) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await services.factCheck(widget.query);
      if (mounted) setState(() => _results = r);
    } on FactCheckException catch (e) {
      if (mounted) setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final services = AppServices.maybeOf(context);
    if (services == null || widget.query.isEmpty) return const SizedBox.shrink();
    return ListenableBuilder(listenable: services.settings, builder: (context, _) => _card(context, services));
  }

  Widget _card(BuildContext context, AppServices services) {
    final pal = Palette.of(context);
    return SectionCard(
      title: 'Published fact-checks',
      icon: Icons.manage_search_rounded,
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text('See what professional fact-checkers found about this headline. '
            'Only the search text below is sent to Google.',
            style: TextStyle(color: pal.muted, fontSize: 13)),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          decoration: BoxDecoration(
            color: pal.cardBorder.withValues(alpha: 0.35),
            borderRadius: BorderRadius.circular(10),
          ),
          child: Text('\u201c${widget.query}\u201d', style: const TextStyle(fontSize: 13, fontStyle: FontStyle.italic)),
        ),
        const SizedBox(height: 10),
        if (_results == null && services.keyRequired && services.settings.factCheckKey.isEmpty)
          _KeySetup(services: services, onSaved: () => _search(services))
        else if (_results == null)
          OutlinedButton.icon(
            key: const Key('factcheck_search'),
            onPressed: _busy ? null : () => _search(services),
            icon: _busy
                ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.search_rounded),
            label: Text(_busy ? 'Searching\u2026' : 'Search fact-checks'),
          ),
        if (_error != null) ...[
          const SizedBox(height: 10),
          InfoBanner(icon: Icons.info_outline_rounded, text: _error!.message),
          if (_error!.needsKey)
            TextButton.icon(
              key: const Key('factcheck_settings'),
              onPressed: () async {
                await showFactCheckKeyDialog(context, services.settings);
                if (mounted && services.settings.factCheckKey.isNotEmpty) _search(services);
              },
              icon: const Icon(Icons.key_rounded, size: 18),
              label: const Text('Add API key'),
            ),
        ],
        if (_results != null && _results!.isEmpty)
          InfoBanner(
            icon: Icons.search_off_rounded,
            text: 'No published fact-checks found for this headline. That does not mean it is true or false; '
                'many stories are never fact-checked.',
          ),
        if (_results != null)
          for (final f in _results!.take(6)) _FactCheckTile(check: f),
      ]),
    );
  }
}

class _FactCheckTile extends StatelessWidget {
  const _FactCheckTile({required this.check});

  final FactCheck check;

  @override
  Widget build(BuildContext context) {
    final pal = Palette.of(context);
    final (Color fg, Color bg) = switch (check.tone) {
      RatingTone.falseClaim => (pal.fakeChipText, pal.fakeChip),
      RatingTone.trueClaim => (pal.realChipText, pal.realChip),
      RatingTone.mixed => (pal.warn, pal.warnBg),
      RatingTone.unknown => (pal.muted, pal.cardBorder),
    };
    final meta = [check.publisher, check.date].where((s) => s.isNotEmpty).join(' \u00b7 ');
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => openLink(context, check.url),
        child: Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(borderRadius: BorderRadius.circular(12), border: Border.all(color: pal.cardBorder)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              if (check.rating.isNotEmpty)
                Flexible(
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                    decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(999)),
                    child: Text(check.rating,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(color: fg, fontWeight: FontWeight.w700, fontSize: 12)),
                  ),
                ),
              const Spacer(),
              Icon(Icons.open_in_new_rounded, size: 16, color: pal.muted),
            ]),
            const SizedBox(height: 6),
            Text(check.claim.isNotEmpty ? check.claim : check.title,
                maxLines: 3, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w600)),
            if (meta.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(meta, style: TextStyle(color: pal.muted, fontSize: 12)),
            ],
          ]),
        ),
      ),
    );
  }
}

/// Shown instead of the search button until a Google API key is saved.
class _KeySetup extends StatelessWidget {
  const _KeySetup({required this.services, required this.onSaved});

  final AppServices services;
  final VoidCallback onSaved;

  @override
  Widget build(BuildContext context) {
    final pal = Palette.of(context);
    return Container(
      key: const Key('factcheck_setup'),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.primary.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        const Text('One-time setup needed', style: TextStyle(fontWeight: FontWeight.w700)),
        const SizedBox(height: 4),
        Text('Fact-check search uses Google\u2019s free Fact Check Tools API. Create a free API key '
            '(about 5 minutes), then paste it here once.',
            style: TextStyle(color: pal.muted, fontSize: 13, height: 1.4)),
        const SizedBox(height: 10),
        Wrap(spacing: 8, runSpacing: 4, children: [
          FilledButton.tonalIcon(
            key: const Key('factcheck_add_key'),
            onPressed: () async {
              await showFactCheckKeyDialog(context, services.settings);
              if (services.settings.factCheckKey.isNotEmpty) onSaved();
            },
            icon: const Icon(Icons.key_rounded, size: 18),
            label: const Text('Add API key'),
          ),
          TextButton.icon(
            onPressed: () => openLink(context, factCheckKeyHelpUrl),
            icon: const Icon(Icons.open_in_new_rounded, size: 18),
            label: const Text('Get a free key'),
          ),
        ]),
      ]),
    );
  }
}
