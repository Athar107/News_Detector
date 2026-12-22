// Offline fake news classifier: a Dart port of the Python pipeline
// (src/preprocessing.py -> TF-IDF -> linear model -> Platt calibration).
//
// The model file (assets/model.json) is produced by `python -m src.export_mobile`.
// test/classifier_test.dart checks that the results match Python.
import 'dart:convert';
import 'dart:math' as math;

/// Text cleaning identical to `clean_text` in src/preprocessing.py.
class TextCleaner {
  // Python's \w in Unicode mode = letters, numbers and underscore.
  static const _w = r'[\p{L}\p{N}_]';

  static final _reutersDateline = RegExp(
    "(?:(?<!$_w)[A-Z][A-Z ,'/&-]{0,60}\\s)?\\(Reuters\\)\\s*[-\u2013\u2014]\\s*",
    unicode: true,
  );
  static final _reutersToken = RegExp(
    r'\(?(?<!' + _w + r')reuters(?!' + _w + r')\)?',
    caseSensitive: false,
    unicode: true,
  );
  static final _imageCredit = RegExp(
    r'(featured image|photo|image)\s*(via|by|credit:?)[^\n]{0,120}$',
    caseSensitive: false,
    unicode: true,
  );
  static final _url = RegExp(
    r'(https?://\S+|www\.\S+|pic\.twitter\.com/\S+|\S+\.com/\S+)',
    caseSensitive: false,
    unicode: true,
  );
  static final _handle = RegExp('@$_w+', unicode: true);
  static final _apostrophes = RegExp("[\u2018\u2019\u02bc'`]");
  static final _whitespace = RegExp(r'\s+', unicode: true);

  /// Headline and body joined the same way as `combine_title_text`.
  static String combine(String title, String text) {
    final t = title.trim(), x = text.trim();
    if (t.isNotEmpty && x.isNotEmpty) return '$t . $x';
    return t.isNotEmpty ? t : x;
  }

  static String clean(String text) {
    var s = text.replaceFirst(_reutersDateline, '');
    s = s.replaceAll(_reutersToken, ' ');
    s = s.replaceAll(_imageCredit, ' ');
    s = s.replaceAll(_url, ' ');
    s = s.replaceAll(_handle, ' ');
    s = s.replaceAll(_apostrophes, ' ');
    return s.replaceAll(_whitespace, ' ').trim();
  }
}

class WordWeight {
  const WordWeight(this.word, this.weight);
  final String word;
  final double weight;
}

class Prediction {
  const Prediction({
    required this.isFake,
    required this.fakeProbability,
    required this.score,
    required this.wordCount,
    required this.fakeWords,
    required this.realWords,
  });

  final bool isFake;

  /// Calibrated probability that the text is FAKE-like (0..1).
  final double fakeProbability;

  /// Raw decision score of the linear model (positive = FAKE-like).
  final double score;
  final int wordCount;
  final List<WordWeight> fakeWords;
  final List<WordWeight> realWords;

  String get label => isFake ? 'FAKE' : 'REAL';

  /// Probability of the predicted label.
  double get confidence => isFake ? fakeProbability : 1 - fakeProbability;

  bool get isShort => wordCount < FakeNewsClassifier.minWordsWarning;
}

class FakeNewsClassifier {
  FakeNewsClassifier._({
    required this.modelName,
    required this.trainingArticles,
    required this.disclaimer,
    required Map<String, int> vocabulary,
    required List<double> idf,
    required List<double> coef,
    required double intercept,
    required double calA,
    required double calB,
    required this.stopWords,
  })  : _vocabulary = vocabulary,
        _terms = vocabulary.keys.toList(growable: false),
        _idf = idf,
        _coef = coef,
        _intercept = intercept,
        _calA = calA,
        _calB = calB;

  static const minWordsWarning = 20;
  static final _token = RegExp(r'[\p{L}\p{N}_]{2,}', unicode: true);

  final String modelName;
  final int trainingArticles;
  final String disclaimer;

  final Map<String, int> _vocabulary;
  final List<String> _terms;
  final List<double> _idf;
  final List<double> _coef;
  final double _intercept;
  final double _calA;
  final double _calB;

  /// English stop words (scikit-learn's list), used by the reliability check.
  final Set<String> stopWords;

  int get vocabularySize => _terms.length;

  /// Whether the model saw this word or phrase in training.
  bool knows(String term) => _vocabulary.containsKey(term);

  factory FakeNewsClassifier.fromJsonString(String source) {
    final j = jsonDecode(source) as Map<String, dynamic>;
    if (j['format_version'] != 1) {
      throw const FormatException('Unsupported model.json format');
    }
    final terms = (j['terms'] as List).cast<String>();
    final vocab = <String, int>{for (var i = 0; i < terms.length; i++) terms[i]: i};
    List<double> nums(String k) =>
        (j[k] as List).map((e) => (e as num).toDouble()).toList(growable: false);
    final cal = j['calibration'] as Map<String, dynamic>;
    return FakeNewsClassifier._(
      modelName: j['model_name'] as String,
      trainingArticles: j['training_articles'] as int,
      disclaimer: j['disclaimer'] as String,
      vocabulary: vocab,
      idf: nums('idf'),
      coef: nums('coef'),
      intercept: (j['intercept'] as num).toDouble(),
      calA: (cal['a'] as num).toDouble(),
      calB: (cal['b'] as num).toDouble(),
      stopWords: ((j['stop_words'] as List?) ?? const []).cast<String>().toSet(),
    );
  }

  /// TF-IDF vector (feature index -> weight), as scikit-learn's
  /// TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, norm='l2').
  Map<int, double> vectorize(String cleaned) {
    final tokens = _token.allMatches(cleaned.toLowerCase()).map((m) => m[0]!).toList();
    final counts = <int, int>{};
    void add(String term) {
      final i = _vocabulary[term];
      if (i != null) counts[i] = (counts[i] ?? 0) + 1;
    }

    for (final t in tokens) {
      add(t);
    }
    for (var i = 0; i + 1 < tokens.length; i++) {
      add('${tokens[i]} ${tokens[i + 1]}');
    }
    final weights = <int, double>{
      for (final e in counts.entries) e.key: (1 + math.log(e.value)) * _idf[e.key],
    };
    final norm = math.sqrt(weights.values.fold<double>(0, (s, w) => s + w * w));
    if (norm > 0) {
      weights.updateAll((_, w) => w / norm);
    }
    return weights;
  }

  /// Contribution of each feature (word or two-word phrase) present in the text:
  /// TF-IDF weight x coefficient. Positive = toward FAKE.
  Map<String, double> termContributions(String title, String text) {
    final x = vectorize(TextCleaner.clean(TextCleaner.combine(title, text)));
    return {for (final e in x.entries) _terms[e.key]: e.value * _coef[e.key]};
  }

  /// Raw model score (higher = more FAKE-like); the intercept for empty text.
  double rawScore(String title, String text) {
    final x = vectorize(TextCleaner.clean(TextCleaner.combine(title, text)));
    var score = _intercept;
    x.forEach((i, w) => score += w * _coef[i]);
    return score;
  }

  /// Calibrated FAKE probability for a raw score.
  double probability(double score) => 1 / (1 + math.exp(-(_calA * score + _calB)));

  /// Throws [ArgumentError] when there is no text to analyze.
  Prediction predict(String title, String text, {int topWords = 6}) {
    final cleaned = TextCleaner.clean(TextCleaner.combine(title, text));
    if (cleaned.isEmpty) {
      throw ArgumentError('Please enter a headline and/or article text.');
    }
    final x = vectorize(cleaned);
    var score = _intercept;
    final contributions = <WordWeight>[];
    x.forEach((i, w) {
      final c = w * _coef[i];
      score += c;
      contributions.add(WordWeight(_terms[i], c));
    });
    final p = probability(score);
    contributions.sort((a, b) => b.weight.compareTo(a.weight));
    return Prediction(
      isFake: p >= 0.5,
      fakeProbability: p,
      score: score,
      wordCount: cleaned.split(' ').length,
      fakeWords: contributions.where((c) => c.weight > 0).take(topWords).toList(),
      realWords: contributions.reversed
          .where((c) => c.weight < 0)
          .take(topWords)
          .map((c) => WordWeight(c.word, -c.weight))
          .toList(),
    );
  }
}
