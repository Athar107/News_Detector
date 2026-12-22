// Features around the model: writing checks, word highlights, reading an
// article from a link, and a shareable report.
// Mirrors src/analysis.py; test/analysis_test.dart checks they agree.
import 'package:html/dom.dart' as dom;
import 'package:html/parser.dart' as html_parser;
import 'package:http/http.dart' as http;

import 'classifier.dart';

const _w = r'[\p{L}\p{N}_]';
final _word = RegExp('$_w+', unicode: true);

const sensationalPhrases = [
  "you won't believe", 'you wont believe', 'shocking', 'breaking', 'bombshell', 'exposed',
  'share this', "before it's deleted", 'before they delete', 'wake up', 'mainstream media',
  "they don't want you to know", 'what happens next', 'must see', 'must watch', 'unbelievable',
  'the truth about', 'destroys', 'slams', 'goes viral', 'jaw-dropping', 'read more', 'watch:',
];
const attributionWords = [
  'said', 'says', 'according to', 'told', 'reported', 'spokesperson',
  'spokesman', 'spokeswoman', 'statement', 'officials',
];

class WritingSignal {
  const WritingSignal(this.key, this.label, this.warn, this.detail);
  final String key;
  final String label;
  final bool warn;
  final String detail;
}

String _norm(String text) => text.toLowerCase().replaceAll(RegExp('[\u2018\u2019\u02bc`]'), "'");

int _countWhole(String haystack, String needle) => RegExp(
      '(?<!$_w)${RegExp.escape(needle)}(?!$_w)',
      unicode: true,
    ).allMatches(haystack).length;

String _s(int n) => n == 1 ? '' : 's';

/// Rule-based checks, separate from the model.
List<WritingSignal> writingSignals(String title, String text) {
  final full = TextCleaner.combine(title, text);
  final low = _norm(full);
  final words = _word.allMatches(full).map((m) => m[0]!).toList();
  final n = words.isEmpty ? 1 : words.length;
  final out = <WritingSignal>[];

  final found = sensationalPhrases.where(low.contains).toList();
  out.add(WritingSignal(
    'sensational',
    'Sensational language',
    found.isNotEmpty,
    found.isNotEmpty
        ? 'Found: ${found.take(5).map((p) => '\u201c$p\u201d').join(', ')}'
        : 'No typical clickbait phrases found.',
  ));

  final letters = RegExp(r'^\p{L}+$', unicode: true);
  final caps = words
      .where((w) => w.length >= 3 && letters.hasMatch(w) && w.toUpperCase() == w && w.toLowerCase() != w)
      .toList();
  out.add(WritingSignal(
    'caps',
    'ALL-CAPS words',
    caps.length >= 3 && caps.length / n > 0.03,
    '${caps.length} word${_s(caps.length)} in capitals'
        '${caps.isNotEmpty ? ' (e.g. ${caps.take(3).join(', ')}).' : '.'}',
  ));

  final excl = '!'.allMatches(full).length;
  out.add(WritingSignal('exclamation', 'Exclamation marks', excl >= 3, '$excl exclamation mark${_s(excl)}.'));

  final attributions = attributionWords.fold<int>(0, (sum, a) => sum + _countWhole(low, a));
  out.add(WritingSignal(
    'sources',
    'Named sources',
    attributions < 2,
    '$attributions attribution${_s(attributions)} (\u201csaid\u201d, \u201caccording to\u201d, \u2026).'
        '${attributions >= 2 ? '' : ' Reliable reporting usually says who said what.'}',
  ));

  final secondPerson =
      RegExp('(?<!$_w)(you|your|you\'re|youre)(?!$_w)', unicode: true).allMatches(low).length;
  out.add(WritingSignal(
    'address',
    'Speaks to the reader',
    secondPerson / n > 0.02 && secondPerson >= 3,
    '\u201cyou/your\u201d used $secondPerson time${_s(secondPerson)}.',
  ));

  out.add(WritingSignal(
    'length',
    'Article length',
    words.length < 150,
    '${words.length} words.${words.length >= 150 ? '' : ' Short texts give less reliable results.'}',
  ));
  return out;
}

/// The text split into pieces, each with a weight (positive = toward FAKE).
/// A word gets its own contribution plus half of each two-word phrase it is part of.
List<(String, double)> wordHighlights(FakeNewsClassifier model, String title, String text) {
  final content = TextCleaner.combine(title, text);
  final contrib = model.termContributions(title, text);
  final pieces = <String>[];
  final weights = <double>[];
  final wordPos = <int>[];
  var last = 0;
  for (final m in _word.allMatches(content)) {
    if (m.start > last) {
      pieces.add(content.substring(last, m.start));
      weights.add(0);
    }
    pieces.add(m[0]!);
    weights.add(0);
    if (m[0]!.length >= 2) wordPos.add(pieces.length - 1);
    last = m.end;
  }
  if (last < content.length) {
    pieces.add(content.substring(last));
    weights.add(0);
  }
  final toks = [for (final i in wordPos) pieces[i].toLowerCase()];
  for (var k = 0; k < wordPos.length; k++) {
    weights[wordPos[k]] += contrib[toks[k]] ?? 0;
    if (k + 1 < toks.length) {
      final c = contrib['${toks[k]} ${toks[k + 1]}'] ?? 0;
      weights[wordPos[k]] += c / 2;
      weights[wordPos[k + 1]] += c / 2;
    }
  }
  return [for (var i = 0; i < pieces.length; i++) (pieces[i], weights[i])];
}

class ArticleFetchException implements Exception {
  const ArticleFetchException(this.message);
  final String message;
  @override
  String toString() => message;
}

/// Downloads a news page and returns (headline, body).
Future<(String, String)> fetchArticle(String url, {http.Client? client}) async {
  var u = url.trim();
  if (!RegExp(r'^https?://', caseSensitive: false).hasMatch(u)) u = 'https://$u';
  final uri = Uri.tryParse(u);
  if (uri == null || uri.host.isEmpty) throw const ArticleFetchException('That does not look like a web address.');
  final c = client ?? http.Client();
  try {
    final resp = await c.get(uri, headers: {
      'User-Agent': 'Mozilla/5.0 (compatible; FakeNewsDetector/1.0)',
      'Accept': 'text/html,application/xhtml+xml',
    }).timeout(const Duration(seconds: 12));
    if (resp.statusCode >= 400) {
      throw ArticleFetchException('The site answered with error ${resp.statusCode}.');
    }
    return extractArticle(resp.body);
  } on ArticleFetchException {
    rethrow;
  } catch (e) {
    throw const ArticleFetchException('Could not open the link. Check your internet connection and the address.');
  } finally {
    if (client == null) c.close();
  }
}

String _text(dom.Element e) => e.text.replaceAll(RegExp(r'\s+'), ' ').trim();

(String, String) extractArticle(String htmlText) {
  final doc = html_parser.parse(htmlText);
  for (final tag in ['script', 'style', 'noscript', 'nav', 'header', 'footer', 'aside', 'form', 'figure']) {
    for (final e in doc.querySelectorAll(tag)) {
      e.remove();
    }
  }
  var title = doc.querySelector('meta[property="og:title"]')?.attributes['content']?.trim() ?? '';
  if (title.isEmpty) {
    final h1 = doc.querySelector('h1');
    final t = doc.querySelector('title');
    title = h1 != null ? _text(h1) : (t != null ? _text(t) : '');
  }
  final root = doc.querySelector('article') ?? doc.querySelector('main') ?? doc.body ?? doc.documentElement!;
  final body = root.querySelectorAll('p').map(_text).where((p) => p.length >= 40).join('\n\n');
  if (body.isEmpty) {
    throw const ArticleFetchException('No article text was found on that page. Copy and paste the text instead.');
  }
  return (title, body);
}

String formatPercent(double p) {
  if (p >= 0.999) return '>99.9%';
  if (p <= 0.001) return '<0.1%';
  return '${(p * 100).toStringAsFixed(1)}%';
}

String buildReport({
  required String title,
  required String text,
  required Prediction result,
  required List<WritingSignal> signals,
  required String disclaimer,
  String sourceUrl = '',
  DateTime? when,
}) {
  final t = when ?? DateTime.now();
  String two(int v) => v.toString().padLeft(2, '0');
  final b = StringBuffer()
    ..writeln('FAKE NEWS DETECTOR: ANALYSIS REPORT')
    ..writeln('Date: ${t.year}-${two(t.month)}-${two(t.day)} ${two(t.hour)}:${two(t.minute)}');
  if (sourceUrl.isNotEmpty) b.writeln('Source: $sourceUrl');
  b
    ..writeln('Headline: ${title.trim().isEmpty ? '(none)' : title.trim()}')
    ..writeln()
    ..writeln('Verdict: ${result.isFake ? 'Looks like FAKE news' : 'Looks like REAL news'}')
    ..writeln('Confidence: ${formatPercent(result.confidence)}');
  if (result.fakeWords.isNotEmpty) {
    b.writeln('Words pointing to FAKE: ${result.fakeWords.map((w) => w.word).join(', ')}');
  }
  if (result.realWords.isNotEmpty) {
    b.writeln('Words pointing to REAL: ${result.realWords.map((w) => w.word).join(', ')}');
  }
  b
    ..writeln()
    ..writeln('Writing checks:');
  for (final s in signals) {
    b.writeln('  [${s.warn ? '!' : 'ok'}] ${s.label}: ${s.detail}');
  }
  b
    ..writeln()
    ..writeln(disclaimer);
  final excerpt = text.trim();
  if (excerpt.isNotEmpty) {
    b
      ..writeln()
      ..writeln('Article excerpt:')
      ..write(excerpt.length > 600 ? '${excerpt.substring(0, 600)}\u2026' : excerpt);
  }
  return b.toString();
}
