import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../core/theme/app_theme.dart';
import '../../core/utils/format.dart';
import '../../data/models/course.dart';
import '../../data/models/interview.dart';
import '../../domain/interview_controller.dart';
import '../../domain/learning_controller.dart';
import '../../ui/widgets/app_components.dart';
import '../hr/hr_setup_screen.dart';
import '../interview/interview_screen.dart';
import '../interview/interview_setup_screen.dart';
import '../interview/results_screen.dart';
import '../questions/practice_question_screen.dart';
import '../questions/questions_screen.dart';
import '../shell/app_shell.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final catalog = context.read<CourseCatalog>();
    final learning = context.watch<LearningController>();
    final interviews = context.watch<InterviewController>();
    final session = interviews.session;
    final now = DateTime.now();
    final daily = catalog.dailyQuestion(now);
    final thisWeek = _thisWeekCount(interviews.recent);

    return AppScrollView(
      padding: const EdgeInsets.fromLTRB(20, 18, 20, 28),
      children: [
        Row(
          children: [
            const AppLogo(showWordmark: true),
            const Spacer(),
            IconButton.filledTonal(
              onPressed: () => _openQuestions(context),
              icon: const Icon(Icons.search_rounded),
              tooltip: 'Search the question bank',
            ),
          ],
        ),
        const SizedBox(height: 24),
        Text(
          greetingFor(now).toUpperCase(),
          style: Theme.of(context).textTheme.labelSmall?.copyWith(
            letterSpacing: 1.7,
            fontWeight: FontWeight.w800,
            color: Theme.of(context).colorScheme.primary,
          ),
        ),
        const SizedBox(height: 8),
        Text(
          'Ready for your\nnext interview?',
          style: Theme.of(context).textTheme.displaySmall,
        ),
        const SizedBox(height: 10),
        Text(
          'Rehearse the real conversation with an AI interviewer, then review the evidence in your answers.',
          style: Theme.of(context).textTheme.bodyMedium
              ?.copyWith(color: Theme.of(context).colorScheme.onSurfaceVariant),
        ),
        const SizedBox(height: 22),
        GradientHeroCard(
          eyebrow: 'AI mock interview',
          title: 'Start with the role you want.',
          description: 'Choose your résumé, paste the job description, and practise one question at a time.',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              FilledButton.icon(
                onPressed: () => _openMockSetup(context),
                style: FilledButton.styleFrom(
                  backgroundColor: Colors.white,
                  foregroundColor: AppTheme.brandDeep,
                  minimumSize: const Size(0, 54),
                ),
                icon: const Icon(Icons.play_arrow_rounded),
                label: const Text('Start mock interview'),
              ),
              const SizedBox(height: 10),
              OutlinedButton.icon(
                onPressed: () => _openHrSetup(context),
                style: OutlinedButton.styleFrom(
                  foregroundColor: Colors.white,
                  side: BorderSide(color: Colors.white.withValues(alpha: 0.38)),
                  minimumSize: const Size(0, 52),
                ),
                icon: const Icon(Icons.swap_horiz_rounded),
                label: const Text('Practice as interviewer'),
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  Icon(
                    Icons.local_fire_department_rounded,
                    size: 17,
                    color: AppTheme.mint.withValues(alpha: 0.95),
                  ),
                  const SizedBox(width: 6),
                  Flexible(
                    child: Text(
                      thisWeek == 1
                          ? '1 practice session this week'
                          : '$thisWeek practice sessions this week',
                      style: Theme.of(context).textTheme.labelSmall?.copyWith(
                        color: Colors.white.withValues(alpha: 0.72),
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        if (session != null) ...[
          const SectionHeader(title: 'Continue'),
          _ContinueCard(
            session: session,
            onTap: () => _openActive(context, session),
          ),
        ],
        SectionHeader(
          title: 'Today’s practice',
          actionLabel: 'Question bank',
          onAction: () => _openQuestions(context),
        ),
        SurfaceCard(
          onTap: () => _openPracticeQuestion(context, daily),
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  TagPill(label: daily.category),
                  const Spacer(),
                  Icon(
                    Icons.north_east_rounded,
                    size: 18,
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                  ),
                ],
              ),
              const SizedBox(height: 14),
              Text(
                daily.text,
                style: Theme.of(context).textTheme.titleLarge
                    ?.copyWith(height: 1.35),
              ),
              const SizedBox(height: 10),
              Text(
                'Focus · ${daily.focus}',
                style: Theme.of(context).textTheme.labelMedium?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        const SectionHeader(title: 'Learning'),
        Row(
          children: [
            Expanded(
              child: MetricTile(
                value: '${catalog.courses.length}',
                label: 'Courses',
                icon: Icons.auto_stories_outlined,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: MetricTile(
                value: '${catalog.lessonCount}',
                label: 'Lessons',
                icon: Icons.checklist_rounded,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: MetricTile(
                value: '${catalog.questions.length}',
                label: 'Questions',
                icon: Icons.forum_outlined,
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        SurfaceCard(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              IconBadge(
                icon: Icons.track_changes_rounded,
                color: AppTheme.mint,
                size: 40,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  learning.completedLessonCount == 0
                      ? 'Your progress starts with one lesson.'
                      : '${learning.completedLessonCount} lessons complete · '
                            '${learning.bookmarkedCourseCount} saved courses',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
              ),
              TextButton(
                onPressed: () => ShellScope.maybeOf(context)?.select(2),
                child: const Text('Browse'),
              ),
            ],
          ),
        ),
        if (interviews.recent.isNotEmpty) ...[
          SectionHeader(
            title: 'Recent interviews',
            actionLabel: 'View all',
            onAction: () => ShellScope.maybeOf(context)?.select(1),
          ),
          for (final item in interviews.recent.take(3)) ...[
            _RecentTile(
              item: item,
              isActive: item.id == session?.id,
              onTap: () => _openRecent(context, item, session),
            ),
            const SizedBox(height: 10),
          ],
        ],
        const SizedBox(height: 16),
        Text(
          'Built for practice. Interview feedback is guidance, not a hiring decision.',
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.labelSmall
              ?.copyWith(color: Theme.of(context).colorScheme.onSurfaceVariant),
        ),
      ],
    );
  }

  static int _thisWeekCount(List<InterviewSummary> recent) {
    final now = DateTime.now();
    final start = DateTime(
      now.year,
      now.month,
      now.day,
    ).subtract(Duration(days: now.weekday - 1));
    return recent.where((item) => item.updatedAt.isAfter(start)).length;
  }

  void _openMockSetup(BuildContext context) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(builder: (_) => const InterviewSetupScreen()),
    );
  }

  void _openHrSetup(BuildContext context) {
    Navigator.of(context)
        .push(MaterialPageRoute<void>(builder: (_) => const HrSetupScreen()));
  }

  void _openQuestions(BuildContext context) {
    Navigator.of(context)
        .push(MaterialPageRoute<void>(builder: (_) => const QuestionsScreen()));
  }

  void _openPracticeQuestion(BuildContext context, CourseQuestion question) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PracticeQuestionScreen(question: question),
      ),
    );
  }

  void _openActive(BuildContext context, MockInterviewSession session) {
    final completed = session.status == 'completed';
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => completed
            ? ResultsScreen(
                interviewId: session.id,
                role: session.role,
                initialResults: session.results,
              )
            : const InterviewScreen(),
      ),
    );
  }

  void _openRecent(
    BuildContext context,
    InterviewSummary item,
    MockInterviewSession? active,
  ) {
    if (active?.id == item.id) {
      _openActive(context, active!);
      return;
    }
    if (item.isCompleted) {
      Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => ResultsScreen(
            interviewId: item.id,
            role: item.role,
            initialResults: null,
          ),
        ),
      );
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text(
          'Only your latest interview can be resumed. Start a new interview to keep practising.',
        ),
      ),
    );
  }
}

class _ContinueCard extends StatelessWidget {
  const _ContinueCard({required this.session, required this.onTap});

  final MockInterviewSession session;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final displayNumber = session.lastEvaluation == null
        ? session.answeredCount + 1
        : session.answeredCount;
    final title = session.questionCount > 0
        ? 'Question ${displayNumber.clamp(1, session.questionCount)} of ${session.questionCount}'
        : 'Question $displayNumber';
    return SurfaceCard(
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const IconBadge(icon: Icons.play_circle_outline_rounded),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      session.role,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 3),
                    Text(
                      session.results?.isCompleted == true
                          ? 'Interview complete · view report'
                          : title,
                      style: Theme.of(context).textTheme.bodySmall
                          ?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, color: scheme.onSurfaceVariant),
            ],
          ),
          if (session.results?.isCompleted != true &&
              session.progress != null) ...[
            const SizedBox(height: 16),
            ClipRRect(
              borderRadius: BorderRadius.circular(99),
              child: LinearProgressIndicator(
                value: session.progress,
                minHeight: 7,
                backgroundColor: scheme.outlineVariant.withValues(alpha: 0.4),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _RecentTile extends StatelessWidget {
  const _RecentTile({
    required this.item,
    required this.onTap,
    required this.isActive,
  });

  final InterviewSummary item;
  final VoidCallback onTap;
  final bool isActive;

  @override
  Widget build(BuildContext context) {
    final color = statusColor(context, item.status);
    final detail = item.questionCount > 0
        ? '${item.answeredCount} of ${item.questionCount} answered'
        : '${item.answeredCount} answered';
    return SurfaceCard(
      onTap: onTap,
      padding: const EdgeInsets.all(16),
      radius: 20,
      child: Row(
        children: [
          IconBadge(
            icon: item.isCompleted
                ? Icons.insights_rounded
                : Icons.record_voice_over_outlined,
            color: color,
            size: 42,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        item.role,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: Theme.of(context).textTheme.titleSmall
                            ?.copyWith(fontWeight: FontWeight.w700),
                      ),
                    ),
                    if (item.overallScore != null)
                      Text(
                        '${item.overallScore}',
                        style: Theme.of(context).textTheme.titleMedium
                            ?.copyWith(
                              color: color,
                              fontWeight: FontWeight.w800,
                            ),
                      ),
                  ],
                ),
                const SizedBox(height: 3),
                Text(
                  '$detail · ${timeAgo(item.updatedAt)}'
                  '${isActive ? ' · current' : ''}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 6),
          Icon(
            Icons.chevron_right_rounded,
            color: Theme.of(context).colorScheme.onSurfaceVariant,
          ),
        ],
      ),
    );
  }
}
