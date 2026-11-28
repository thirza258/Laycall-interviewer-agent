import 'package:flutter_test/flutter_test.dart';
import 'package:interviewer/core/network/api_exception.dart';
import 'package:interviewer/core/utils/ids.dart';
import 'package:interviewer/data/models/course.dart';
import 'package:interviewer/data/models/hr_interview.dart';
import 'package:interviewer/data/models/interview.dart';
import 'package:interviewer/domain/learning_state.dart';

void main() {
  group('interview models', () {
    test('mock session survives a JSON round trip', () {
      final now = DateTime.utc(2026, 1, 2, 3, 4, 5);
      final session = MockInterviewSession(
        id: 7,
        role: 'Backend Engineer',
        jobDescription: 'Design APIs and operate them in production.',
        resumeName: 'resume.pdf',
        questionCount: 5,
        answeredCount: 1,
        status: 'in_progress',
        createdAt: now,
        updatedAt: now,
        currentQuestion: QuestionDto(
          questionId: 11,
          question: 'How would you design a rate limiter?',
        ),
        pendingAnswer: AnswerDto(
          id: 21,
          questionId: 11,
          answer: 'Use a token bucket.',
          createdAt: now,
        ),
        lastAnswer: 'Use a token bucket.',
        draftAnswer: 'Use a token bucket.',
        draftQuestionId: 11,
        turns: [
          InterviewTurn(
            question: QuestionDto(
              questionId: 10,
              question: 'Tell me about caching.',
            ),
            answer: 'I used Redis.',
            evaluation: AnswerEvaluation(
              technicalScore: 8,
              communicationScore: 7,
              feedback: 'A concrete example would help.',
            ),
            answeredAt: now,
          ),
        ],
      );

      final restored = MockInterviewSession.fromJson(session.toJson());

      expect(restored.id, 7);
      expect(restored.role, 'Backend Engineer');
      expect(restored.pendingAnswer?.id, 21);
      expect(restored.draftQuestionId, 11);
      expect(restored.turns.single.evaluation.technicalScore, 8);
      expect(restored.progress, closeTo(0.2, 0.0001));
      expect(restored.toSummary().overallScore, isNull);
    });

    test('results parse nullable scores safely', () {
      final results = InterviewResults.fromJson({
        'interview_id': 3,
        'status': 'completed',
        'overall_score': null,
        'technical_score': null,
        'communication_score': null,
        'strengths': [],
        'weaknesses': ['Explain trade-offs.'],
        'recommendations': [],
      });

      expect(results.isCompleted, isTrue);
      expect(results.hasReport, isFalse);
      expect(results.weaknesses, ['Explain trade-offs.']);
    });
  });

  group('HR models', () {
    test('backend session parses into coachable feedback', () {
      final session = HrSession.fromJson({
        'id': '8f16f99d-9f5b-4cb8-b6b7-1e593ed9e19a',
        'profile': {
          'name': 'Alex Morgan',
          'role': 'Product manager',
          'level': 'mid',
          'skills': ['Strategy', 'Communication'],
          'background': 'Fintech startup.',
        },
        'status': 'completed',
        'turns': [
          {
            'request_id': '2f983bb7-ea4a-4dec-a247-cf1dd5c8b852',
            'question': 'Tell me about yourself.',
            'answer': 'I work on product discovery.',
            'created_at': '2026-01-02T03:04:05Z',
          },
        ],
        'feedback': {
          'summary': 'You opened clearly and built on the answer.',
          'question_quality': 8,
          'follow_up_quality': 7,
          'strengths': ['Clear opening'],
          'improvements': ['Quantify the outcome'],
          'covered_skills': ['Strategy'],
          'suggested_questions': ['What changed after launch?'],
        },
        'created_at': '2026-01-02T03:04:05Z',
        'max_turns': 30,
      });

      expect(session.isCompleted, isTrue);
      expect(session.profile.skills, ['Strategy', 'Communication']);
      expect(session.feedback?.coveredSkills, ['Strategy']);
      expect(session.toSummary(DateTime.utc(2026, 1, 3)).questionQuality, 8);
    });

    test('draft retains its idempotency retry key', () {
      final draft = HrDraft(
        text: 'What did you measure?',
        requestId: 'request-1',
        expectedTurnCount: 2,
        requestQuestion: 'What did you measure?',
      );
      final restored = HrDraft.fromJson(draft.toJson());
      expect(restored.isPendingRequest, isTrue);
      expect(restored.expectedTurnCount, 2);
      expect(restored.requestQuestion, 'What did you measure?');
    });
  });

  group('course catalog', () {
    final catalog = CourseCatalog.fromJson({
      'categories': ['Technical'],
      'courses': [
        {
          'id': 'apis',
          'title': 'Design reliable APIs',
          'description': 'Learn contracts, limits and failure behaviour.',
          'level': 'Intermediate',
          'category': 'Technical',
          'minutes': 7,
          'resources': [],
          'lessons': [
            {
              'id': 'limits',
              'key': 'apis/limits',
              'title': 'Rate limiting',
              'summary': 'Protect a service from bursts.',
              'steps': ['Choose a limit'],
              'example': 'A token bucket.',
              'exercise': 'Draw the flow.',
              'minutes': 7,
              'questions': [
                {
                  'id': 'apis/limits/1',
                  'text': 'How would you design a rate limiter?',
                  'focus': 'System design',
                  'guide': 'Name a strategy and explain the trade-off.',
                  'courseId': 'apis',
                  'courseTitle': 'Design reliable APIs',
                  'lessonId': 'limits',
                  'category': 'Technical',
                },
              ],
            },
          ],
        },
      ],
    });

    test('parses nested lessons and questions', () {
      expect(catalog.courses.length, 1);
      expect(catalog.lessonCount, 1);
      expect(catalog.questions.length, 1);
      expect(catalog.questions.single.courseTitle, 'Design reliable APIs');
    });

    test('search covers lesson and question text', () {
      expect(catalog.searchCourses('rate limiter'), hasLength(1));
      expect(
        catalog.searchCourses('rate limiter', category: 'Foundations'),
        isEmpty,
      );
      expect(catalog.searchQuestions('trade-off'), hasLength(1));
    });
  });

  test('learning state round-trips progress, notes and practice', () {
    final state = LearningState(
      completedLessons: {'apis/limits'},
      bookmarkedCourses: {'apis'},
      notes: {'apis/limits': 'Review token bucket maths.'},
      practiceAnswers: {'apis/limits/1': 'Use a leaky bucket for smoothing.'},
    );
    final restored = LearningState.fromJson(state.toJson());
    expect(restored.completedLessons, {'apis/limits'});
    expect(restored.bookmarkedCourses, {'apis'});
    expect(restored.notes['apis/limits'], contains('token bucket'));
    expect(restored.practiceAnswers['apis/limits/1'], contains('leaky bucket'));
  });

  group('safe errors and ids', () {
    test('rate limit hides internal detail', () {
      final error = ApiException.fromStatus(
        429,
        detail: 'openrouter upstream raw',
      );
      expect(error.message, contains('busy'));
      expect(error.message, isNot(contains('openrouter')));
    });

    test('conflict exposes user-actionable server detail', () {
      final error = ApiException.fromStatus(
        409,
        detail: 'This conversation changed. Reload before asking again.',
      );
      expect(error.message, contains('Reload'));
      expect(error.isConflict, isTrue);
    });

    test('UUID generation produces RFC 4122 v4 shape', () {
      final uuid = generateUuidV4();
      expect(
        RegExp(
          r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
        ).hasMatch(uuid),
        isTrue,
      );
      expect(generateUuidV4(), isNot(uuid));
    });
  });
}
