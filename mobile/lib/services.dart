import 'package:flutter/widgets.dart';

import 'factcheck.dart';
import 'settings.dart';

typedef FactCheckSearch = Future<List<FactCheck>> Function(String query);

/// Shared app services, available to every screen.
class AppServices extends InheritedWidget {
  const AppServices(
      {super.key, required this.settings, required this.factCheck, this.keyRequired = true, required super.child});

  final SettingsStore settings;
  final FactCheckSearch factCheck;

  /// Whether [factCheck] needs the Google API key from [settings] (false for test doubles).
  final bool keyRequired;

  static AppServices? maybeOf(BuildContext context) => context.dependOnInheritedWidgetOfExactType<AppServices>();

  @override
  bool updateShouldNotify(AppServices old) => settings != old.settings || factCheck != old.factCheck || keyRequired != old.keyRequired;
}
