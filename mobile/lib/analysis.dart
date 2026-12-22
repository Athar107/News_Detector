// Features around the model: writing checks, word highlights, reading an
// article from a link, a shareable report, a reliability check, a
// sentence-by-sentence breakdown, and checking many headlines at once.
// Mirrors src/analysis.py; test/analysis_test.dart checks they agree.
import 'dart:async';

import 'package:flutter/foundation.dart' show kIsWeb;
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

/// Shown in the browser version, where websites cannot be downloaded (browser security, CORS).
const webLinkLimitation = 'Your browser does not let this web version read other websites. Link checking '
    'works in the Android app and in the Streamlit web app. Here, copy the article text and paste it in '
    'the Article tab.';

/// Why a download failed, in plain words.
String fetchFailureMessage(Object error, {bool onWeb = kIsWeb}) {
  if (error is TimeoutException) return 'The website took too long to answer. Try again, or paste the text.';
  if (onWeb) return webLinkLimitation;
  final e = error.toString();
  if (e.contains('Failed host lookup') || e.contains('No address associated')) {
    return 'Could not find that website. Check the address and your internet connection.';
  }
  if (e.contains('Handshake') || e.contains('CERTIFICATE')) {
    return 'Could not open a secure connection to that website. Paste the article text instead.';
  }
  if (e.contains('Connection refused') || e.contains('Connection reset') || e.contains('Network is unreachable')) {
    return 'Could not connect to that website. Check your internet connection, or paste the text.';
  }
  return 'Could not open the link. Check your internet connection and the address, or paste the text.';
}

String statusMessage(int code) => switch (code) {
      401 || 403 || 429 => 'This website blocks automatic reading (error $code). Open the article in your '
          'browser, copy the text and paste it in the Article tab.',
      404 || 410 => 'That page was not found (error $code). Check the address.',
      _ => 'The website answered with error $code. Try again later, or paste the text.',
    };

/// Downloads a news page and returns (headline, body).
Future<(String, String)> fetchArticle(String url, {http.Client? client}) async {
  var u = url.trim();
  if (!RegExp(r'^https?://', caseSensitive: false).hasMatch(u)) u = 'https://$u';
  final uri = Uri.tryParse(u);
  if (uri == null || uri.host.isEmpty) throw const ArticleFetchException('That does not look like a web address.');
  final c = client ?? http.Client();
  try {
    final resp = await c.get(uri, headers: {
      // a standard mobile-browser identification; many news sites refuse unknown clients
      'User-Agent': 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) '
          'Chrome/124.0 Mobile Safari/537.36 FakeNewsDetector/1.3',
      'Accept': 'text/html,application/xhtml+xml',
      'Accept-Language': 'en',
    }).timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) throw ArticleFetchException(statusMessage(resp.statusCode));
    return extractArticle(resp.body);
  } on ArticleFetchException {
    rethrow;
  } catch (e) {
    throw ArticleFetchException(fetchFailureMessage(e));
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
  if (body.split(RegExp(r'\s+')).length < 60) {
    throw const ArticleFetchException('That page has very little article text. It may be a home page or a list '
        'of stories: open a single article and check its link, or paste the text.');
  }
  return (title, body);
}

String formatPercent(double p) {
  if (p >= 0.999) return '>99.9%';
  if (p <= 0.001) return '<0.1%';
  return '${(p * 100).toStringAsFixed(1)}%';
}

// ------------------------------------------------------------------ reliability
// Same rules and thresholds as src/analysis.py (set on the test split).
const minStopwordShare = 0.15;
const minFamiliarShare = 0.40;
const shortTextWords = 50;
const unsureConfidence = 0.75;
final _latinWord = RegExp(r"[A-Za-z']+");
final _letter = RegExp(r'\p{L}', unicode: true);
final _digits = RegExp(r'^\p{Nd}+$', unicode: true);
final _modelToken = RegExp(r'[\p{L}\p{N}_]{2,}', unicode: true);

enum ReliabilityLevel { good, caution, unsupported }

class Reliability {
  const Reliability(this.level, this.title, this.reasons);
  final ReliabilityLevel level;
  final String title;
  final List<String> reasons;
  bool get noVerdict => level == ReliabilityLevel.unsupported;
}

String _stripQuotes(String w) => w.replaceAll(RegExp(r"^'+|'+$"), '');

/// (is it English?, reason). The model only learned English news.
(bool, String) languageOk(FakeNewsClassifier model, String title, String text) {
  final full = TextCleaner.combine(title, text);
  final letters = _letter.allMatches(full).map((m) => m[0]!).toList();
  if (letters.isNotEmpty &&
      letters.where((c) => c.codeUnits.any((u) => u > 127)).length / letters.length > 0.3) {
    return (false, 'The text is not in English (non-Latin script).');
  }
  final words = _latinWord.allMatches(full).map((m) => _stripQuotes(m[0]!.toLowerCase())).toList();
  final share = words.where(model.stopWords.contains).length / (words.isEmpty ? 1 : words.length);
  if ((words.length >= 25 && share < minStopwordShare) || (words.length >= 12 && words.length < 25 && share < 0.06)) {
    return (false, 'The text does not look like English (for example Roman Urdu or Spanish).');
  }
  return (true, '');
}

/// Share of the content words the model saw in training, and how many were counted.
(double, int) familiarShare(FakeNewsClassifier model, String title, String text) {
  final cleaned = TextCleaner.clean(TextCleaner.combine(title, text)).toLowerCase();
  final toks = _modelToken
      .allMatches(cleaned)
      .map((m) => m[0]!)
      .where((t) => !model.stopWords.contains(t) && !_digits.hasMatch(t))
      .toList();
  if (toks.isEmpty) return (1.0, 0);
  return (toks.where(model.knows).length / toks.length, toks.length);
}

Reliability assessReliability(FakeNewsClassifier model, String title, String text, Prediction result,
    [List<WritingSignal>? signals]) {
  final (ok, why) = languageOk(model, title, text);
  if (!ok) {
    return Reliability(ReliabilityLevel.unsupported, "Can't judge this text",
        [why, 'The model only learned from English news, so any verdict would be a guess.']);
  }
  final reasons = <String>[];
  if (result.wordCount < shortTextWords) {
    reasons.add('Short text (${result.wordCount} words). Paste the full article for a more dependable result.');
  }
  final (share, counted) = familiarShare(model, title, text);
  if (counted >= 15 && share < minFamiliarShare) {
    reasons.add('Many words are new to the model (only ${(share * 100).round()}% were seen in training), '
        'so the topic may be outside what it learned.');
  }
  if (result.confidence < unsureConfidence) {
    reasons.add('The model is unsure (confidence ${formatPercent(result.confidence)}).');
  }
  signals ??= writingSignals(title, text);
  final words = _latinWord.allMatches(TextCleaner.combine(title, text)).map((m) => m[0]!.toLowerCase()).toList();
  const firstPersonWords = {'i', 'we', 'us', 'our', 'my', 'me'};
  final firstPerson = words.where(firstPersonWords.contains).length / (words.isEmpty ? 1 : words.length);
  final flagged = {for (final s in signals) if (s.warn) s.key};
  if (flagged.contains('address') || flagged.contains('exclamation') || (words.length >= 20 && firstPerson > 0.03)) {
    reasons.add('It reads like an opinion or social-media post. These are often marked FAKE even when '
        'the facts are true.');
  }
  if (reasons.isNotEmpty) return Reliability(ReliabilityLevel.caution, 'Use this result with caution', reasons);
  return const Reliability(ReliabilityLevel.good, 'The model can read this text well',
      ['English news-style text of good length, on familiar topics.']);
}

// ------------------------------------------------------------------ sentence breakdown
final _sentenceSplit = RegExp('(?<=[.!?])["\u201d\')\\]]*\\s+|\n+');

List<String> splitSentences(String text, {int maxSentences = 60}) => text
    .split(_sentenceSplit)
    .map((p) => p.trim())
    .where((p) => p.isNotEmpty)
    .take(maxSentences)
    .toList();

/// How much the article's score drops when each sentence is removed (positive = toward FAKE).
List<double> sentenceEffects(FakeNewsClassifier model, String title, List<String> sentences) {
  if (sentences.isEmpty) return const [];
  final full = model.rawScore(title, sentences.join(' '));
  return [
    for (var i = 0; i < sentences.length; i++)
      full - model.rawScore(title, [...sentences.take(i), ...sentences.skip(i + 1)].join(' ')),
  ];
}

// ------------------------------------------------------------------ many headlines at once
class BatchRow {
  const BatchRow(this.text, this.prediction, this.reliability);
  final String text;
  final Prediction? prediction;
  final Reliability? reliability;
}

List<BatchRow> checkMany(FakeNewsClassifier model, List<String> lines) => [
      for (final line in lines.map((l) => l.trim()).where((l) => l.isNotEmpty))
        () {
          try {
            final p = model.predict(line, '');
            return BatchRow(line, p, assessReliability(model, line, '', p));
          } on ArgumentError {
            return BatchRow(line, null, null);
          }
        }(),
    ];

String buildReport({
  required String title,
  required String text,
  required Prediction result,
  required List<WritingSignal> signals,
  required String disclaimer,
  String sourceUrl = '',
  DateTime? when,
  Reliability? reliability,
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
    ..writeln(reliability != null && reliability.noVerdict
        ? 'Verdict: not given (${reliability.reasons.first})'
        : 'Verdict: ${result.isFake ? 'Looks like FAKE news' : 'Looks like REAL news'}');
  if (reliability != null) {
    b.writeln('Reliability: ${reliability.title}');
    for (final r in reliability.reasons) {
      b.writeln('  - $r');
    }
  }
  if (reliability == null || !reliability.noVerdict) {
    b.writeln('Confidence: ${formatPercent(result.confidence)}');
  }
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
