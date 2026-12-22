import 'package:flutter/services.dart';

/// What another app shared with us, turned into something to analyze.
class SharedInput {
  const SharedInput.link(this.url)
      : title = '',
        body = '';
  const SharedInput.text(this.title, this.body) : url = '';

  final String url;
  final String title;
  final String body;
  bool get isLink => url.isNotEmpty;
}

final _url = RegExp(r'https?://[^\s<>"]+', caseSensitive: false);

/// A share that is mostly a link ("Look at this https://...") is checked as a link;
/// otherwise the text is analyzed, with a short first line used as the headline.
SharedInput? parseShared(String raw) {
  final text = raw.trim();
  if (text.isEmpty) return null;
  final urls = _url.allMatches(text).map((m) => m[0]!.replaceAll(RegExp(r'[.,;:!?)\]]+$'), '')).toList();
  final rest = text.replaceAll(_url, ' ').trim();
  final restWords = rest.split(RegExp(r'\s+')).where((w) => w.isNotEmpty).length;
  if (urls.isNotEmpty && restWords < 25) return SharedInput.link(urls.first);
  final lines = text.split(RegExp(r'\r?\n')).map((l) => l.trim()).toList();
  final first = lines.first;
  final remaining = lines.skip(1).join('\n').trim();
  final firstWords = first.split(RegExp(r'\s+')).length;
  if (remaining.isNotEmpty && firstWords <= 20) return SharedInput.text(first, remaining);
  return SharedInput.text('', text);
}

/// Text shared from other apps through Android's "Share" menu (see MainActivity.kt).
class ShareReceiver {
  static const _channel = MethodChannel('fake_news_detector/share');

  /// Calls [onShared] with the text that opened the app, and with any text shared later.
  static Future<void> listen(void Function(String text) onShared) async {
    _channel.setMethodCallHandler((call) async {
      if (call.method == 'shared' && call.arguments is String) onShared(call.arguments as String);
    });
    try {
      final initial = await _channel.invokeMethod<String>('getInitialShare');
      if (initial != null && initial.trim().isNotEmpty) onShared(initial);
    } on MissingPluginException {
      // not on Android (tests, web, iOS): sharing into the app is not available
    } on PlatformException {
      // ignore
    }
  }
}
