import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

class HistoryEntry {
  const HistoryEntry({
    required this.id,
    required this.time,
    required this.title,
    required this.body,
    required this.url,
    required this.isFake,
    required this.confidence,
    this.noVerdict = false,
  });

  final String id;
  final DateTime time;
  final String title;
  final String body;
  final String url;
  final bool isFake;
  final double confidence;

  /// True when the text was not English, so no verdict was given.
  final bool noVerdict;

  String get displayTitle {
    if (title.trim().isNotEmpty) return title.trim();
    final b = body.trim().replaceAll(RegExp(r'\s+'), ' ');
    return b.isEmpty ? '(untitled)' : (b.length > 80 ? '${b.substring(0, 80)}\u2026' : b);
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'time': time.toIso8601String(),
        'title': title,
        'body': body,
        'url': url,
        'isFake': isFake,
        'confidence': confidence,
        'noVerdict': noVerdict,
      };

  factory HistoryEntry.fromJson(Map<String, dynamic> j) => HistoryEntry(
        id: j['id'] as String,
        time: DateTime.parse(j['time'] as String),
        title: j['title'] as String,
        body: j['body'] as String,
        url: (j['url'] as String?) ?? '',
        isFake: j['isFake'] as bool,
        confidence: (j['confidence'] as num).toDouble(),
        noVerdict: (j['noVerdict'] as bool?) ?? false,
      );
}

/// Saved checks, newest first, kept on the device only.
class HistoryStore extends ChangeNotifier {
  static const _key = 'history_v1';
  static const maxEntries = 50;
  static const _maxBodyChars = 20000;

  final List<HistoryEntry> _entries = [];
  List<HistoryEntry> get entries => List.unmodifiable(_entries);

  Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_key);
    _entries.clear();
    if (raw != null) {
      try {
        _entries.addAll((jsonDecode(raw) as List).map((e) => HistoryEntry.fromJson(e as Map<String, dynamic>)));
      } on FormatException {
        // ignore a corrupt store
      }
    }
    notifyListeners();
  }

  Future<void> _save() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_key, jsonEncode(_entries.map((e) => e.toJson()).toList()));
  }

  Future<void> add({
    required String title,
    required String body,
    required String url,
    required bool isFake,
    required double confidence,
    bool noVerdict = false,
  }) async {
    _entries.removeWhere((e) => e.title == title && e.body.startsWith(body.substring(0, body.length.clamp(0, 200))));
    _entries.insert(
      0,
      HistoryEntry(
        id: DateTime.now().microsecondsSinceEpoch.toString(),
        time: DateTime.now(),
        title: title,
        body: body.length > _maxBodyChars ? body.substring(0, _maxBodyChars) : body,
        url: url,
        isFake: isFake,
        confidence: confidence,
        noVerdict: noVerdict,
      ),
    );
    if (_entries.length > maxEntries) _entries.removeRange(maxEntries, _entries.length);
    notifyListeners();
    await _save();
  }

  Future<void> remove(String id) async {
    _entries.removeWhere((e) => e.id == id);
    notifyListeners();
    await _save();
  }

  Future<void> clear() async {
    _entries.clear();
    notifyListeners();
    await _save();
  }
}
