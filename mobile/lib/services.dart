import 'package:flutter/widgets.dart';

import 'factcheck.dart';
import 'settings.dart';

typedef FactCheckSearch = Future<List<FactCheck>> Function(String query);

/// Shared app services, available to every screen.
class AppServices extends InheritedWidget {
  const AppServices({super.key, required this.settings, required this.factCheck, required super.child});

  final SettingsStore settings;
  final FactCheckSearch factCheck;

  static AppServices? maybeOf(BuildContext context) => context.dependOnInheritedWidgetOfExactType<AppServices>();

  @override
  bool updateShouldNotify(AppServices old) => settings != old.settings || factCheck != old.factCheck;
}
