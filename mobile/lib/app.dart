import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'core/storage/app_store.dart';
import 'core/theme/app_theme.dart';
import 'domain/auth_controller.dart';
import 'features/auth/login_screen.dart';
import 'features/settings/settings_controller.dart';
import 'features/shell/app_shell.dart';
import 'ui/widgets/app_components.dart';

class LaycallApp extends StatelessWidget {
  const LaycallApp({super.key});

  @override
  Widget build(BuildContext context) {
    final preference = context.watch<SettingsController>().themePreference;
    final auth = context.watch<AuthController>();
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
      home: switch (auth.state) {
        AuthState.checking => const _StartupScreen(),
        AuthState.signedOut => const LoginScreen(),
        AuthState.signedIn => const AppShell(),
      },
    );
  }
}

class _StartupScreen extends StatelessWidget {
  const _StartupScreen();

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            AppLogo(size: 56),
            SizedBox(height: 18),
            CircularProgressIndicator(),
          ],
        ),
      ),
    );
  }
}
