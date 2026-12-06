import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:interviewer/app.dart';
import 'package:interviewer/core/network/api_client.dart';
import 'package:interviewer/core/storage/app_store.dart';
import 'package:interviewer/core/voice/voice_service.dart';
import 'package:interviewer/data/models/auth.dart';
import 'package:interviewer/data/models/course.dart';
import 'package:interviewer/data/repositories/hr_repository.dart';
import 'package:interviewer/data/repositories/interview_repository.dart';
import 'package:interviewer/domain/auth_controller.dart';
import 'package:interviewer/domain/hr_controller.dart';
import 'package:interviewer/domain/interview_controller.dart';
import 'package:interviewer/domain/learning_controller.dart';
import 'package:interviewer/features/settings/settings_controller.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _FakeDictation implements DictationService {
  @override
  Future<void> cancel() async {}

  @override
  void dispose() {}

  @override
  Future<bool> initialize() async => true;

  @override
  Future<void> start({
    required String initialText,
    required void Function(String text) onText,
    required void Function(String message) onError,
    required void Function(bool listening) onListeningChanged,
  }) async {
    onListeningChanged(false);
  }

  @override
  Future<void> stop() async {}
}

class _FakeSpeech implements SpeechSynthesisService {
  @override
  void dispose() {}

  @override
  Future<void> speak(String text) async {}

  @override
  Future<void> stop() async {}
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('home renders and courses tab opens the bundled library', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(430, 932));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    SharedPreferences.setMockInitialValues({});

    final store = await AppStore.create();
    final catalog = (await tester.runAsync(CourseCatalog.load))!;
    final api = ApiClient(
      baseUrl: 'https://example.com',
      client: MockClient((request) async => http.Response('{}', 200)),
    );
    final interviewRepository = InterviewRepository(api);
    final hrRepository = HrRepository(api);

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<AppStore>.value(value: store),
          Provider<CourseCatalog>.value(value: catalog),
          Provider<ApiClient>.value(value: api),
          ChangeNotifierProvider<AuthController>.value(
            value: AuthController(
              api,
              initialUser: const AuthUser(
                id: 'test-user',
                email: 'test@example.com',
                displayName: 'Test User',
                emailVerified: true,
                isAdmin: false,
              ),
            ),
          ),
          Provider<InterviewRepository>.value(value: interviewRepository),
          Provider<HrRepository>.value(value: hrRepository),
          Provider<DictationService>.value(value: _FakeDictation()),
          Provider<SpeechSynthesisService>.value(value: _FakeSpeech()),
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
    await tester.pump(const Duration(milliseconds: 200));

    expect(find.textContaining('Ready for your'), findsOneWidget);
    expect(find.text('Interview academy.'), findsNothing);

    final coursesDestination = find.descendant(
      of: find.byType(NavigationBar),
      matching: find.text('Courses'),
    );
    await tester.tap(coursesDestination);
    await tester.pump(const Duration(milliseconds: 400));

    expect(find.text('Interview academy.'), findsOneWidget);
    expect(find.text('30 courses'), findsOneWidget);

    final firstCourse = find.text('Build your interview game plan').first;
    await tester.ensureVisible(firstCourse);
    await tester.pump();
    final card = find
        .ancestor(of: firstCourse, matching: find.byType(InkWell))
        .first;
    await tester.tap(card);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 600));
    expect(find.text('Start course'), findsOneWidget);
    expect(find.text('Rate limiting'), findsNothing);

    await tester.pageBack();
    await tester.pump(const Duration(milliseconds: 450));

    final practiceDestination = find.descendant(
      of: find.byType(NavigationBar),
      matching: find.text('Practice'),
    );
    await tester.tap(practiceDestination);
    await tester.pump(const Duration(milliseconds: 450));
    expect(find.text('Choose your seat.'), findsOneWidget);

    final settingsDestination = find.descendant(
      of: find.byType(NavigationBar),
      matching: find.text('Settings'),
    );
    await tester.tap(settingsDestination);
    await tester.pump(const Duration(milliseconds: 450));
    expect(find.text('Your app, your data.'), findsOneWidget);
  });
}
