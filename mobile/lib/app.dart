import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'core/storage/app_store.dart';
import 'core/theme/app_theme.dart';
import 'features/settings/settings_controller.dart';
import 'features/shell/app_shell.dart';

class LaycallApp extends StatelessWidget {
  const LaycallApp({super.key});

  @override
  Widget build(BuildContext context) {
    final preference = context.watch<SettingsController>().themePreference;
    final mode = switch (preference) {
      AppThemePreference.light => ThemeMode.light,
      AppThemePreference.dark => ThemeMode.dark,
      AppThemePreference.system => ThemeMode.system,
    };
    return MaterialApp(
      title: 'Laycall Interviewer',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light,
      darkTheme: AppTheme.dark,
      themeMode: mode,
      home: const AppShell(),
    );
  }
}
