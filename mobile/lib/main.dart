import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'app.dart';
import 'core/network/api_client.dart';
import 'core/storage/app_store.dart';
import 'core/storage/secure_token_store.dart';
import 'core/voice/voice_service.dart';
import 'data/models/course.dart';
import 'data/repositories/hr_repository.dart';
import 'data/repositories/interview_repository.dart';
import 'domain/auth_controller.dart';
import 'domain/hr_controller.dart';
import 'domain/interview_controller.dart';
import 'domain/learning_controller.dart';
import 'features/settings/settings_controller.dart';
import 'ui/widgets/app_components.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  try {
    final store = await AppStore.create();
    final catalog = await CourseCatalog.load();
    final secureTokens = SecureTokenStore();
    final api = ApiClient(tokenStore: secureTokens);
    final authController = AuthController(api);
    unawaited(authController.initialize());
    final interviewRepository = InterviewRepository(api);
    final hrRepository = HrRepository(api);
    final dictation = DeviceDictationService();
    final speech = DeviceSpeechSynthesisService();

    runApp(
      MultiProvider(
        providers: [
          Provider<AppStore>.value(value: store),
          Provider<CourseCatalog>.value(value: catalog),
          Provider<ApiClient>.value(value: api),
          ChangeNotifierProvider<AuthController>.value(value: authController),
          Provider<InterviewRepository>.value(value: interviewRepository),
          Provider<HrRepository>.value(value: hrRepository),
          Provider<DictationService>.value(value: dictation),
          Provider<SpeechSynthesisService>.value(value: speech),
          ChangeNotifierProvider(
            create: (_) => InterviewController(interviewRepository, store),
          ),
          ChangeNotifierProvider(
            create: (_) => HrController(hrRepository, store),
          ),
          ChangeNotifierProvider(create: (_) => LearningController(store)),
          ChangeNotifierProvider(create: (_) => SettingsController(store, api)),
        ],
        child: const LaycallApp(),
      ),
    );
  } catch (_) {
    runApp(const _BootstrapFailureApp());
  }
}

class _BootstrapFailureApp extends StatelessWidget {
  const _BootstrapFailureApp();

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      home: Scaffold(
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const AppLogo(size: 56),
                const SizedBox(height: 20),
                Text(
                  'Laycall Interviewer could not start',
                  style: Theme.of(context).textTheme.headlineSmall,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 8),
                Text(
                  'Close the app and open it again. Your saved learning progress is untouched.',
                  style: Theme.of(context).textTheme.bodyMedium,
                  textAlign: TextAlign.center,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
