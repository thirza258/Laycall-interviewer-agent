import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/theme/app_theme.dart';
import '../../core/utils/format.dart';
import '../../data/models/interview.dart';
import '../../data/repositories/interview_repository.dart';
import '../../domain/interview_controller.dart';
import '../../ui/widgets/app_components.dart';
import 'interview_setup_screen.dart';

class ResultsScreen extends StatefulWidget {
  const ResultsScreen({
    super.key,
    required this.interviewId,
    this.role,
    this.initialResults,
  });

  final int interviewId;
  final String? role;
  final InterviewResults? initialResults;

  @override
  State<ResultsScreen> createState() => _ResultsScreenState();
}

class _ResultsScreenState extends State<ResultsScreen> {
  InterviewResults? _results;
  ApiException? _error;
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    _results = widget.initialResults;
    _load(showLoading: _results == null);
  }

  Future<void> _load({bool showLoading = true}) async {
    if (_loading) return;
    setState(() {
      _loading = true;
      _error = null;
      if (showLoading) _results = null;
    });
    try {
      final result = await context.read<InterviewRepository>().getResults(
        widget.interviewId,
      );
      if (!mounted) return;
      setState(() {
        _results = result;
        _error = null;
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() => _error = error);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final results = _results;
    if (results == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Interview report')),
        body: Padding(
          padding: const EdgeInsets.all(20),
          child: Center(
            child: _loading
                ? const BusyInline(label: 'Loading your interview report…')
                : EmptyState(
                    icon: Icons.insights_outlined,
                    title: 'The report is not ready',
                    message: _error?.message ?? 'Complete the interview answers, then try loading the report again.',
                    action: FilledButton.icon(
                      onPressed: _load,
                      icon: const Icon(Icons.refresh_rounded),
                      label: const Text('Try again'),
                    ),
                  ),
          ),
        ),
      );
    }

    final completed = results.isCompleted;
    final reportReady = results.hasReport;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Interview report'),
        actions: [
          IconButton(
            onPressed: _loading ? null : () => _load(showLoading: false),
            icon: const Icon(Icons.refresh_rounded),
            tooltip: 'Refresh report',
          ),
          const SizedBox(width: 6),
        ],
      ),
      body: AppScrollView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 30),
        children: [
          if (_loading && reportReady)
            const Padding(
              padding: EdgeInsets.only(bottom: 12),
              child: BusyInline(label: 'Refreshing the latest report…'),
            ),
          if (_error != null) ...[
            ErrorNotice(
              error: _error!,
              onRetry: () => _load(showLoading: false),
              retryLabel: 'Retry report',
            ),
            const SizedBox(height: 14),
          ],
          PageHeading(
            eyebrow: completed ? 'Interview complete' : 'Interview in progress',
            title: widget.role ?? 'Your interview',
            subtitle: reportReady
                ? 'Scores and coaching generated from the answers in this interview.'
                : 'Your answers are complete. The final assessment is still being prepared.',
          ),
          _ScoreHero(
            overall: results.overallScore,
            technical: results.technicalScore,
            communication: results.communicationScore,
          ),
          if (!reportReady) ...[
            const SizedBox(height: 16),
            SurfaceCard(
              padding: const EdgeInsets.all(18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Final report pending',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 5),
                  Text(
                    'The AI evaluator needs a moment to finish the final review. Your completed answers are saved on the server.',
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      color: Theme.of(context).colorScheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 14),
                  FilledButton.icon(
                    onPressed: _loading
                        ? null
                        : () => _load(showLoading: false),
                    icon: const Icon(Icons.refresh_rounded),
                    label: const Text('Retry report'),
                  ),
                ],
              ),
            ),
          ],
          if (reportReady) ...[
            const SectionHeader(title: 'What stood out'),
            _ListCard(
              icon: Icons.trending_up_rounded,
              color: AppTheme.success,
              title: 'Strengths',
              items: results.strengths,
              emptyMessage: 'No specific strengths were listed in this report.',
            ),
            const SizedBox(height: 12),
            _ListCard(
              icon: Icons.construction_rounded,
              color: AppTheme.warning,
              title: 'Areas to improve',
              items: results.weaknesses,
              emptyMessage: 'No improvement areas were listed in this report.',
            ),
            if (results.recommendations.isNotEmpty) ...[
              const SizedBox(height: 12),
              _ListCard(
                icon: Icons.route_rounded,
                color: AppTheme.brand,
                title: 'Recommended next steps',
                items: results.recommendations,
                emptyMessage: '',
              ),
            ],
            const SectionHeader(title: 'Keep the momentum'),
            if (_hasLocalTranscript) ...[
              OutlinedButton.icon(
                onPressed: _showTranscript,
                icon: const Icon(Icons.forum_outlined),
                label: const Text('Review your answers'),
              ),
              const SizedBox(height: 10),
            ],
            FilledButton.icon(
              onPressed: _practiceAgain,
              icon: const Icon(Icons.replay_rounded),
              label: const Text('Practice again'),
            ),
            const SizedBox(height: 8),
            Text(
              'A new interview starts with a fresh résumé upload and question set.',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.labelSmall?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ],
          if (results.completedAt != null) ...[
            const SizedBox(height: 18),
            Text(
              'Completed ${formatDate(results.completedAt!)}',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.labelSmall?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ],
      ),
    );
  }

  bool get _hasLocalTranscript {
    final session = context.read<InterviewController>().session;
    return session?.id == widget.interviewId && session!.turns.isNotEmpty;
  }

  void _practiceAgain() {
    Navigator.of(context).pushReplacement(
      MaterialPageRoute<void>(builder: (_) => const InterviewSetupScreen()),
    );
  }

  void _showTranscript() {
    final session = context.read<InterviewController>().session;
    if (session == null || session.id != widget.interviewId) return;
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (sheetContext) {
        final scheme = Theme.of(sheetContext).colorScheme;
        return FractionallySizedBox(
          heightFactor: 0.86,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(22, 6, 14, 12),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        'Your answers',
                        style: Theme.of(sheetContext).textTheme.titleLarge,
                      ),
                    ),
                    IconButton(
                      onPressed: () => Navigator.of(sheetContext).pop(),
                      icon: const Icon(Icons.close_rounded),
                      tooltip: 'Close',
                    ),
                  ],
                ),
              ),
              Divider(color: scheme.outlineVariant),
              Expanded(
                child: ListView.separated(
                  padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
                  itemCount: session.turns.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 18),
                  itemBuilder: (_, index) {
                    final turn = session.turns[index];
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'QUESTION ${index + 1}',
                          style: Theme.of(sheetContext).textTheme.labelSmall
                              ?.copyWith(
                                color: scheme.primary,
                                fontWeight: FontWeight.w800,
                                letterSpacing: 1.3,
                              ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          turn.question.question,
                          style: Theme.of(sheetContext).textTheme.titleSmall,
                        ),
                        const SizedBox(height: 10),
                        SurfaceCard(
                          padding: const EdgeInsets.all(14),
                          child: Text(
                            turn.answer,
                            style: Theme.of(sheetContext).textTheme.bodyMedium,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            TagPill(
                              label:
                                  'Technical ${turn.evaluation.technicalScore ?? '—'}/10',
                            ),
                            TagPill(
                              label:
                                  'Communication ${turn.evaluation.communicationScore ?? '—'}/10',
                            ),
                          ],
                        ),
                      ],
                    );
                  },
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _ScoreHero extends StatelessWidget {
  const _ScoreHero({
    required this.overall,
    required this.technical,
    required this.communication,
  });

  final int? overall;
  final int? technical;
  final int? communication;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return SurfaceCard(
      padding: const EdgeInsets.all(22),
      child: Column(
        children: [
          SizedBox(
            width: 132,
            height: 132,
            child: Stack(
              alignment: Alignment.center,
              children: [
                SizedBox(
                  width: 132,
                  height: 132,
                  child: CircularProgressIndicator(
                    value: overall == null
                        ? 0
                        : (overall! / 100).clamp(0.0, 1.0).toDouble(),
                    strokeWidth: 10,
                    backgroundColor: scheme.outlineVariant.withValues(
                      alpha: 0.35,
                    ),
                  ),
                ),
                Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      overall?.toString() ?? '—',
                      style: Theme.of(context).textTheme.displaySmall?.copyWith(
                        fontSize: 38,
                        color: overall == null ? scheme.onSurfaceVariant : null,
                      ),
                    ),
                    Text(
                      overall == null ? 'pending' : 'out of 100',
                      style: Theme.of(context).textTheme.labelSmall
                          ?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 22),
          ScoreBar(
            label: 'Technical skills',
            score: technical,
            color: AppTheme.brand,
          ),
          const SizedBox(height: 16),
          ScoreBar(
            label: 'Communication',
            score: communication,
            color: AppTheme.mint,
          ),
        ],
      ),
    );
  }
}

class _ListCard extends StatelessWidget {
  const _ListCard({
    required this.icon,
    required this.color,
    required this.title,
    required this.items,
    required this.emptyMessage,
  });

  final IconData icon;
  final Color color;
  final String title;
  final List<String> items;
  final String emptyMessage;

  @override
  Widget build(BuildContext context) {
    return SurfaceCard(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              IconBadge(icon: icon, color: color, size: 38),
              const SizedBox(width: 10),
              Text(title, style: Theme.of(context).textTheme.titleMedium),
            ],
          ),
          const SizedBox(height: 12),
          if (items.isEmpty)
            Text(
              emptyMessage,
              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            )
          else
            for (final item in items)
              Padding(
                padding: const EdgeInsets.only(bottom: 9),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Padding(
                      padding: const EdgeInsets.only(top: 7, right: 10),
                      child: Container(
                        width: 6,
                        height: 6,
                        decoration: BoxDecoration(
                          color: color,
                          shape: BoxShape.circle,
                        ),
                      ),
                    ),
                    Expanded(
                      child: Text(
                        item,
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                    ),
                  ],
                ),
              ),
        ],
      ),
    );
  }
}
