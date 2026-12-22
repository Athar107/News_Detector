// ignore_for_file: deprecated_member_use
import 'package:flutter/material.dart';

import 'classifier.dart';
import 'history.dart';
import 'result_view.dart';

String _when(DateTime t) {
  final now = DateTime.now();
  String two(int v) => v.toString().padLeft(2, '0');
  final time = '${two(t.hour)}:${two(t.minute)}';
  final today = DateTime(now.year, now.month, now.day);
  final day = DateTime(t.year, t.month, t.day);
  if (day == today) return 'Today, $time';
  if (day == today.subtract(const Duration(days: 1))) return 'Yesterday, $time';
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return '${t.day} ${months[t.month - 1]} ${t.year}, $time';
}

class HistoryPage extends StatelessWidget {
  const HistoryPage({super.key, required this.model, required this.history});

  final FakeNewsClassifier model;
  final HistoryStore history;

  Future<void> _confirmClear(BuildContext context) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Clear history?'),
        content: const Text('All saved checks will be removed from this phone.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Clear')),
        ],
      ),
    );
    if (ok == true) await history.clear();
  }

  @override
  Widget build(BuildContext context) {
    final pal = Palette.of(context);
    return ListenableBuilder(
      listenable: history,
      builder: (context, _) {
        final items = history.entries;
        return Scaffold(
          appBar: AppBar(
            title: const Text('History', style: TextStyle(fontWeight: FontWeight.w700)),
            actions: [
              if (items.isNotEmpty)
                IconButton(
                  tooltip: 'Clear history',
                  icon: const Icon(Icons.delete_sweep_outlined),
                  onPressed: () => _confirmClear(context),
                ),
            ],
          ),
          body: items.isEmpty
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(32),
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Icon(Icons.history_rounded, size: 64, color: pal.muted),
                      const SizedBox(height: 12),
                      Text('No checks yet', style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 6),
                      Text('Articles you analyze are saved here, on this phone only.',
                          textAlign: TextAlign.center, style: TextStyle(color: pal.muted)),
                    ]),
                  ),
                )
              : ListView.separated(
                  padding: const EdgeInsets.fromLTRB(12, 8, 12, 24),
                  itemCount: items.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 8),
                  itemBuilder: (context, i) {
                    final e = items[i];
                    final color = e.noVerdict ? pal.muted : (e.isFake ? pal.fake : pal.real);
                    return Dismissible(
                      key: ValueKey(e.id),
                      direction: DismissDirection.endToStart,
                      background: Container(
                        alignment: Alignment.centerRight,
                        padding: const EdgeInsets.only(right: 20),
                        decoration: BoxDecoration(color: pal.fakeBg, borderRadius: BorderRadius.circular(16)),
                        child: Icon(Icons.delete_outline_rounded, color: pal.fake),
                      ),
                      onDismissed: (_) => history.remove(e.id),
                      child: Material(
                        color: Theme.of(context).colorScheme.surfaceContainerLowest,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(16),
                          side: BorderSide(color: pal.cardBorder),
                        ),
                        clipBehavior: Clip.antiAlias,
                        child: ListTile(
                          contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                          leading: CircleAvatar(
                            backgroundColor: e.noVerdict ? pal.cardBorder : (e.isFake ? pal.fakeChip : pal.realChip),
                            child: Icon(
                                e.noVerdict
                                    ? Icons.translate_rounded
                                    : (e.isFake ? Icons.report_rounded : Icons.verified_rounded),
                                color: color),
                          ),
                          title: Text(e.displayTitle, maxLines: 2, overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontWeight: FontWeight.w600)),
                          subtitle: Padding(
                            padding: const EdgeInsets.only(top: 4),
                            child: Text(
                              '${e.noVerdict ? 'No verdict' : e.isFake ? 'FAKE-like' : 'REAL-like'} \u00b7 ${_when(e.time)}'
                              '${e.url.isNotEmpty ? ' \u00b7 ${Uri.tryParse(e.url)?.host ?? ''}' : ''}',
                              style: TextStyle(color: pal.muted, fontSize: 12.5),
                            ),
                          ),
                          trailing: const Icon(Icons.chevron_right_rounded),
                          onTap: () => Navigator.of(context).push(MaterialPageRoute(
                            builder: (_) => HistoryDetailPage(model: model, entry: e),
                          )),
                        ),
                      ),
                    );
                  },
                ),
        );
      },
    );
  }
}

class HistoryDetailPage extends StatelessWidget {
  const HistoryDetailPage({super.key, required this.model, required this.entry});

  final FakeNewsClassifier model;
  final HistoryEntry entry;

  @override
  Widget build(BuildContext context) {
    final analysis = Analysis.run(model, entry.title, entry.body, url: entry.url);
    final pal = Palette.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(_when(entry.time))),
      body: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 32), children: [
        Text(entry.displayTitle, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
        if (entry.url.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(entry.url, style: TextStyle(color: pal.muted, fontSize: 12.5)),
          ),
        const SizedBox(height: 16),
        AnalysisView(analysis: analysis, disclaimer: model.disclaimer),
      ]),
    );
  }
}
