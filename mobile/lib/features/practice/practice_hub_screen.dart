import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../core/theme/app_theme.dart';
import '../../core/utils/format.dart';
import '../../data/models/hr_interview.dart';
import '../../data/models/interview.dart';
import '../../domain/hr_controller.dart';
import '../../domain/interview_controller.dart';
import '../../ui/widgets/app_components.dart';
import '../hr/hr_chat_screen.dart';
import '../hr/hr_setup_screen.dart';
import '../interview/interview_screen.dart';
import '../interview/interview_setup_screen.dart';
import '../interview/results_screen.dart';
import '../questions/questions_screen.dart';

class PracticeHubScreen extends StatelessWidget {
  const PracticeHubScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final interviews = context.watch<InterviewController>();
    final hr = context.watch<HrController>();
    final session = interviews.session;
    final hrSession = hr.session;
    final thisWeek = _thisWeekCount(interviews.recent);

    return AppScrollView(
      padding: const EdgeInsets.fromLTRB(20, 20, 20, 28),
      children: [
        const PageHeading(
          eyebrow: 'Practice',
          title: 'Choose your seat.',
          subtitle: 'Answer as the candidate, or take the interviewer’s chair. Both modes save your progress.',
        ),
        if (session != null) ...[
          Text('CONTINUE MOCK INTERVIEW', style: _eyebrow(context)),
          const SizedBox(height: 8),
          SurfaceCard(
            onTap: () => _openSession(context, session),
            child: Row(
              children: [
                const IconBadge(icon: Icons.play_circle_outline_rounded),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        session.role,
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 3),
                      Text(
                        session.results?.isCompleted == true
                            ? 'Complete · review your report'
                            : session.questionCount > 0
                            ? '${session.answeredCount} of ${session.questionCount} answered'
                            : '${session.answeredCount} answered',
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
                const Icon(Icons.arrow_forward_rounded, size: 20),
              ],
            ),
          ),
          const SizedBox(height: 18),
        ],
        if (hrSession != null) ...[
          Text('CONTINUE HR PRACTICE', style: _eyebrow(context)),
          const SizedBox(height: 8),
          SurfaceCard(
            onTap: () => _openHrDirect(context, hrSession),
            child: Row(
              children: [
                IconBadge(
                  icon: Icons.people_alt_outlined,
                  color: AppTheme.mint,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Interview with ${hrSession.profile.name}',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 3),
                      Text(
                        hrSession.isCompleted
                            ? 'Complete · view interviewer feedback'
                            : '${hrSession.turns.length} of ${hrSession.maxTurns} questions',
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
                const Icon(Icons.arrow_forward_rounded, size: 20),
              ],
            ),
          ),
          const SizedBox(height: 18),
        ],
        Text('PICK A MODE', style: _eyebrow(context)),
        const SizedBox(height: 8),
        _ModeCard(
          icon: Icons.record_voice_over_rounded,
          title: 'Mock interview',
          description: 'Upload a résumé, choose a target role and answer AI interview questions with feedback.',
          accent: AppTheme.brand,
          onTap: () => Navigator.of(context).push(
            MaterialPageRoute<void>(
              builder: (_) => const InterviewSetupScreen(),
            ),
          ),
        ),
        const SizedBox(height: 10),
        _ModeCard(
          icon: Icons.people_alt_rounded,
          title: 'HR interview practice',
          description: 'Create a fictional candidate, ask the questions and get coached on your technique.',
          accent: AppTheme.mint,
          onTap: () => Navigator.of(context).push(
            MaterialPageRoute<void>(builder: (_) => const HrSetupScreen()),
          ),
        ),
        const SizedBox(height: 10),
        _ModeCard(
          icon: Icons.menu_book_rounded,
          title: 'Question bank',
          description: 'Browse 180 guided questions across roles, behaviours and interview formats.',
          accent: AppTheme.warning,
          onTap: () => Navigator.of(context).push(
            MaterialPageRoute<void>(builder: (_) => const QuestionsScreen()),
          ),
        ),
        const SectionHeader(title: 'Your practice rhythm'),
        Row(
          children: [
            Expanded(
              child: MetricTile(
                value: '$thisWeek',
                label: 'Mock interviews this week',
                icon: Icons.local_fire_department_outlined,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: MetricTile(
                value: '${interviews.recent.length}',
                label: 'Recent mock interviews',
                icon: Icons.history_rounded,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: MetricTile(
                value: '${hr.recent.length}',
                label: 'HR sessions',
                icon: Icons.forum_outlined,
              ),
            ),
          ],
        ),
        if (interviews.recent.isNotEmpty) ...[
          const SectionHeader(title: 'Recent mock interviews'),
          for (final item in interviews.recent.take(5)) ...[
            _MockRecentTile(
              item: item,
              active: item.id == session?.id,
              onTap: () => _openMockRecent(context, item, session),
            ),
            const SizedBox(height: 8),
          ],
        ],
        if (hr.recent.isNotEmpty) ...[
          const SectionHeader(title: 'Recent HR interviews'),
          for (final item in hr.recent.take(5)) ...[
            _HrRecentTile(
              item: item,
              active: item.id == hr.session?.id,
              onTap: () => _openHrRecent(context, item),
            ),
            const SizedBox(height: 8),
          ],
        ],
        const SizedBox(height: 14),
        const InfoBanner(
          icon: Icons.tips_and_updates_outlined,
          message: 'HR feedback is about your interviewing technique. The fictional candidate is a practice partner, never a hiring assessment.',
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

  TextStyle? _eyebrow(BuildContext context) =>
      Theme.of(context).textTheme.labelSmall?.copyWith(
        color: Theme.of(context).colorScheme.primary,
        letterSpacing: 1.5,
        fontWeight: FontWeight.w800,
      );

  void _openSession(BuildContext context, MockInterviewSession session) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => session.status == 'completed'
            ? ResultsScreen(
                interviewId: session.id,
                role: session.role,
                initialResults: session.results,
              )
            : const InterviewScreen(),
      ),
    );
  }

  void _openHrDirect(BuildContext context, HrSession session) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => HrChatScreen(sessionId: session.id),
      ),
    );
  }

  void _openMockRecent(
    BuildContext context,
    InterviewSummary item,
    MockInterviewSession? active,
  ) {
    if (active?.id == item.id) {
      _openSession(context, active!);
    } else if (item.isCompleted) {
      Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => ResultsScreen(interviewId: item.id, role: item.role),
        ),
      );
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Only your latest interview can continue. Start a new mock interview to practise again.',
          ),
        ),
      );
    }
  }

  Future<void> _openHrRecent(BuildContext context, HrSummary item) async {
    final controller = context.read<HrController>();
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.of(context);
    final opened = await controller.openSession(item.id);
    if (!context.mounted) return;
    if (opened) {
      navigator.push(
        MaterialPageRoute<void>(
          builder: (_) => HrChatScreen(sessionId: item.id),
        ),
      );
    } else {
      messenger.showSnackBar(
        SnackBar(
          content: Text(
            controller.error?.message ?? 'That HR session could not be loaded.',
          ),
        ),
      );
    }
  }
}

class _ModeCard extends StatelessWidget {
  const _ModeCard({
    required this.icon,
    required this.title,
    required this.description,
    required this.accent,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String description;
  final Color accent;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return SurfaceCard(
      onTap: onTap,
      padding: const EdgeInsets.all(18),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          IconBadge(icon: icon, color: accent, size: 48),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 5),
                Text(
                  description,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                    height: 1.5,
                  ),
                ),
              ],
            ),
          ),
          const Padding(
            padding: EdgeInsets.only(top: 9, left: 8),
            child: Icon(Icons.arrow_forward_ios_rounded, size: 16),
          ),
        ],
      ),
    );
  }
}

class _MockRecentTile extends StatelessWidget {
  const _MockRecentTile({
    required this.item,
    required this.active,
    required this.onTap,
  });

  final InterviewSummary item;
  final bool active;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final color = statusColor(context, item.status);
    return SurfaceCard(
      onTap: onTap,
      padding: const EdgeInsets.all(15),
      radius: 18,
      child: Row(
        children: [
          IconBadge(
            icon: item.isCompleted
                ? Icons.insights_rounded
                : Icons.mic_none_rounded,
            color: color,
            size: 40,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  item.role,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.titleSmall
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 2),
                Text(
                  '${statusLabel(item.status)} · ${item.answeredCount} answered · ${timeAgo(item.updatedAt)}'
                  '${active ? ' · current' : ''}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          if (item.overallScore != null)
            StatusPill(
              label: '${item.overallScore}/100',
              color: AppTheme.success,
            ),
        ],
      ),
    );
  }
}

class _HrRecentTile extends StatelessWidget {
  const _HrRecentTile({
    required this.item,
    required this.active,
    required this.onTap,
  });

  final HrSummary item;
  final bool active;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return SurfaceCard(
      onTap: onTap,
      padding: const EdgeInsets.all(15),
      radius: 18,
      child: Row(
        children: [
          IconBadge(
            icon: Icons.person_search_outlined,
            color: item.isCompleted ? AppTheme.success : AppTheme.mint,
            size: 40,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${item.candidateName} · ${item.role}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.titleSmall
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 2),
                Text(
                  '${item.turnCount} questions · ${statusLabel(item.status)} · ${timeAgo(item.updatedAt)}'
                  '${active ? ' · current' : ''}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          if (item.questionQuality != null)
            StatusPill(
              label: '${item.questionQuality}/10',
              color: AppTheme.success,
            ),
        ],
      ),
    );
  }
}
