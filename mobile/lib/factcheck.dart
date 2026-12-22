// Search published fact-checks with Google's Fact Check Tools API
// (https://developers.google.com/fact-check/tools/api). Only the search text
// (normally the headline) is sent, and only when the user taps "Search".
// Mirrors src/factcheck.py.
import 'dart:convert';

import 'package:http/http.dart' as http;

/// Set at build time with --dart-define=FACTCHECK_API_KEY=...; a key saved in the
/// app's settings takes precedence.
const buildTimeFactCheckKey = String.fromEnvironment('FACTCHECK_API_KEY');

const factCheckKeyHelpUrl = 'https://console.cloud.google.com/apis/library/factchecktools.googleapis.com';

enum RatingTone { falseClaim, mixed, trueClaim, unknown }

class FactCheck {
  const FactCheck({
    required this.claim,
    required this.claimant,
    required this.rating,
    required this.publisher,
    required this.url,
    required this.title,
    required this.date,
  });

  final String claim;
  final String claimant;
  final String rating;
  final String publisher;
  final String url;
  final String title;
  final String date;

  RatingTone get tone => ratingTone(rating);
}

class FactCheckException implements Exception {
  const FactCheckException(this.message, {this.needsKey = false});
  final String message;
  final bool needsKey;
  @override
  String toString() => message;
}

const _mixedWords = ['half', 'mix', 'partly', 'partial', 'missing context', 'unproven', 'satire', 'exaggerat',
    'out of context', 'needs context', 'mostly'];
const _falseWords = ['false', 'fake', 'misleading', 'incorrect', 'pants on fire', 'wrong', 'inaccurate',
    'fabricated', 'hoax', 'not true', 'scam', 'distorted', 'baseless', 'no evidence', 'debunked', 'untrue'];
const _trueWords = ['true', 'correct', 'accurate', 'verified', 'confirmed'];

/// Rough colour of a free-text rating such as "False", "Mostly true" or "Missing context".
RatingTone ratingTone(String rating) {
  final r = rating.toLowerCase();
  if (r.contains('mostly false')) return RatingTone.falseClaim;
  if (r.contains('mostly true')) return RatingTone.mixed;
  if (_mixedWords.any(r.contains)) return RatingTone.mixed;
  if (_falseWords.any(r.contains)) return RatingTone.falseClaim;
  if (_trueWords.any(r.contains)) return RatingTone.trueClaim;
  return RatingTone.unknown;
}

/// What to search for: the headline, or else the first sentence of the article,
/// at most [maxChars] characters, cut at a word.
String factCheckQuery(String title, String body, {int maxChars = 150}) {
  String squash(String s) => s.replaceAll(RegExp(r'\s+'), ' ').trim();
  var q = squash(title);
  if (q.isEmpty) {
    final b = squash(body);
    final m = RegExp(r'^.*?[.!?](?=\s|$)').firstMatch(b);
    q = m != null ? m[0]! : b;
  }
  q = squash(q.replaceAll(RegExp(r'https?://\S+'), ''));
  if (q.length > maxChars) {
    final cut = q.substring(0, maxChars);
    final space = cut.lastIndexOf(' ');
    q = space > 40 ? cut.substring(0, space) : cut;
  }
  return q;
}

List<FactCheck> parseFactChecks(Map<String, dynamic> json) {
  final out = <FactCheck>[];
  for (final c in (json['claims'] as List?) ?? const []) {
    final claim = c as Map<String, dynamic>;
    for (final r in (claim['claimReview'] as List?) ?? const []) {
      final review = r as Map<String, dynamic>;
      final publisher = (review['publisher'] as Map<String, dynamic>?) ?? const {};
      final url = (review['url'] as String?) ?? '';
      if (url.isEmpty) continue;
      out.add(FactCheck(
        claim: (claim['text'] as String?)?.trim() ?? '',
        claimant: (claim['claimant'] as String?)?.trim() ?? '',
        rating: (review['textualRating'] as String?)?.trim() ?? '',
        publisher: ((publisher['name'] as String?) ?? (publisher['site'] as String?) ?? '').trim(),
        url: url,
        title: (review['title'] as String?)?.trim() ?? '',
        date: ((review['reviewDate'] as String?) ?? (claim['claimDate'] as String?) ?? '').split('T').first,
      ));
    }
  }
  return out;
}

Future<List<FactCheck>> searchFactChecks(String query, String apiKey,
    {http.Client? client, int pageSize = 8}) async {
  if (apiKey.trim().isEmpty) {
    throw const FactCheckException('Add a free Google API key in About \u2192 Settings \u2192 Fact-check API key to search '
        'published fact-checks.', needsKey: true);
  }
  if (query.trim().isEmpty) throw const FactCheckException('There is no headline to search for.');
  final uri = Uri.https('factchecktools.googleapis.com', '/v1alpha1/claims:search', {
    'query': query,
    'key': apiKey.trim(),
    'pageSize': '$pageSize',
  });
  final c = client ?? http.Client();
  try {
    final resp = await c.get(uri).timeout(const Duration(seconds: 12));
    if (resp.statusCode == 400 && resp.body.contains('API_KEY_INVALID')) {
      throw const FactCheckException('The Google API key is not valid. Check it in About \u2192 Settings \u2192 Fact-check API key.',
          needsKey: true);
    }
    if (resp.statusCode == 403) {
      throw const FactCheckException('This Google API key cannot use the Fact Check Tools API. Enable the API '
          'for your key in Google Cloud Console.', needsKey: true);
    }
    if (resp.statusCode == 429) {
      throw const FactCheckException('Too many searches right now. Please try again in a minute.');
    }
    if (resp.statusCode >= 400) {
      throw FactCheckException('The fact-check search failed (error ${resp.statusCode}).');
    }
    return parseFactChecks(jsonDecode(resp.body) as Map<String, dynamic>);
  } on FactCheckException {
    rethrow;
  } catch (_) {
    throw const FactCheckException('Could not reach the fact-check service. Check your internet connection.');
  } finally {
    if (client == null) c.close();
  }
}
