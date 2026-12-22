import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'factcheck.dart';

/// App settings kept on the phone: whether the intro was seen, and the fact-check API key.
class SettingsStore extends ChangeNotifier {
  static const _introKey = 'intro_seen_v1';
  static const _factCheckKey = 'factcheck_api_key';

  bool _introSeen = false;
  String _savedKey = '';

  bool get introSeen => _introSeen;

  /// The key saved in the app, or else the one built into the app (if any).
  String get factCheckKey => _savedKey.isNotEmpty ? _savedKey : buildTimeFactCheckKey;
  bool get hasSavedKey => _savedKey.isNotEmpty;

  Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    _introSeen = prefs.getBool(_introKey) ?? false;
    _savedKey = prefs.getString(_factCheckKey) ?? '';
    notifyListeners();
  }

  Future<void> setIntroSeen(bool seen) async {
    _introSeen = seen;
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_introKey, seen);
  }

  Future<void> setFactCheckKey(String key) async {
    _savedKey = key.trim();
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    if (_savedKey.isEmpty) {
      await prefs.remove(_factCheckKey);
    } else {
      await prefs.setString(_factCheckKey, _savedKey);
    }
  }
}
