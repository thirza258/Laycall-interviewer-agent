import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../core/theme/app_theme.dart';
import '../../core/voice/voice_service.dart';
import '../../data/models/interview.dart';
import '../../domain/interview_controller.dart';
import '../../ui/widgets/app_components.dart';
import 'interview_setup_screen.dart';
import 'results_screen.dart';

class InterviewScreen extends StatefulWidget {
  const InterviewScreen({super.key});

  @override
  State<InterviewScreen> createState() => _InterviewScreenState();
}

class _InterviewScreenState extends State<InterviewScreen>
    with WidgetsBindingObserver {
  final _answerController = TextEditingController();
  final _scrollController = ScrollController();
  late final InterviewController _interviews;
  late final DictationService _dictation;
  late final SpeechSynthesisService _speech;
  int? _syncedQuestionId;
  bool _listening = false;
  bool _servicesBound = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _interviews = context.read<InterviewController>();
    _dictation = context.read<DictationService>();
    _speech = context.read<SpeechSynthesisService>();
    _interviews.addListener(_onInterviewChanged);
    _servicesBound = true;
    _syncFromSession(initial: true);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final session = _interviews.session;
      if (session != null &&
          session.currentQuestion == null &&
          !session.noMoreQuestions &&
          session.status != 'completed' &&
          !_interviews.busy) {
        _interviews.fetchNextQuestion();
      }
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _interviews.removeListener(_onInterviewChanged);
    if (_listening) {
      _dictation.cancel();
    }
    _speech.stop();
    _interviews.flushDraft();
    _answerController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      _interviews.flushDraft();
      if (_listening) {
        _dictation.stop();
        if (mounted) setState(() => _listening = false);
      }
    }
  }

  void _onInterviewChanged() {
    if (!mounted) return;
    _syncFromSession(initial: false);
  }

  void _syncFromSession({required bool initial}) {
    final session = _interviews.session;
    final questionId = session?.currentQuestion?.questionId;
    if (questionId == null) {
      _syncedQuestionId = null;
      return;
    }
    if (_syncedQuestionId == questionId) return;
    _syncedQuestionId = questionId;
    final canEdit =
        session!.pendingAnswer == null && session.lastEvaluation == null;
    final restored = canEdit && session.draftQuestionId == questionId
        ? session.draftAnswer
        : '';
    _answerController.value = TextEditingValue(
      text: restored,
      selection: TextSelection.collapsed(offset: restored.length),
    );
    WidgetsBinding.instance.addPostFrameCallback((_) => _scrollToEnd());
    if (initial) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _scrollToEnd());
    }
  }

  void _scrollToEnd() {
    if (!_scrollController.hasClients) return;
    _scrollController.animateTo(
      _scrollController.position.maxScrollExtent,
      duration: const Duration(milliseconds: 350),
      curve: Curves.easeOutCubic,
    );
  }

  Future<void> _toggleDictation() async {
    if (!_servicesBound) return;
    if (_listening) {
      await _dictation.stop();
      if (mounted) setState(() => _listening = false);
      return;
    }
    FocusScope.of(context).unfocus();
    await _dictation.start(
      initialText: _answerController.text,
      onText: (text) {
        if (!mounted) return;
        _answerController.value = TextEditingValue(
          text: text,
          selection: TextSelection.collapsed(offset: text.length),
        );
        _interviews.updateDraft(text);
      },
      onError: (message) {
        if (!mounted) return;
        setState(() => _listening = false);
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(message)));
      },
      onListeningChanged: (listening) {
        if (!mounted) return;
        setState(() => _listening = listening);
      },
    );
  }

  Future<void> _submitAnswer() async {
    FocusScope.of(context).unfocus();
    if (_listening) {
      await _dictation.stop();
      if (mounted) setState(() => _listening = false);
    }
    await _interviews.submitAnswer(_answerController.text);
    if (mounted) _scrollToEnd();
  }

  Future<void> _nextQuestion() async {
    await _interviews.fetchNextQuestion();
    if (!mounted) return;
    final session = _interviews.session;
    if (session?.noMoreQuestions == true) {
      _openResults();
    } else {
      _scrollToEnd();
    }
  }

  Future<void> _retryEvaluation() async {
    await _interviews.retryEvaluation();
    if (mounted) _scrollToEnd();
  }

  Future<void> _refreshResults() async {
    await _interviews.refreshResults();
  }

  void _openResults() {
    final session = _interviews.session;
    if (session == null) return;
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => ResultsScreen(
          interviewId: session.id,
          role: session.role,
          initialResults: session.results,
        ),
      ),
    );
  }

  void _openSetup() {
    Navigator.of(context).pushReplacement(
      MaterialPageRoute<void>(builder: (_) => const InterviewSetupScreen()),
    );
  }

  @override
  Widget build(BuildContext context) {
    final controller = context.watch<InterviewController>();
    final session = controller.session;
    if (session == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Mock interview')),
        body: Padding(
          padding: const EdgeInsets.all(20),
          child: Center(
            child: EmptyState(
              icon: Icons.mic_none_rounded,
              title: 'No active interview',
              message: 'Start a mock interview with a résumé and job description to see your first question.',
              action: FilledButton(
                onPressed: _openSetup,
                child: const Text('Start an interview'),
              ),
            ),
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              session.role,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: Theme.of(context).textTheme.titleMedium,
            ),
            Text(
              'AI mock interview',
              style: Theme.of(context).textTheme.labelSmall?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
        actions: [
          if (session.turns.isNotEmpty)
            IconButton(
              onPressed: () => _showTranscript(session),
              icon: const Icon(Icons.forum_outlined),
              tooltip: 'Review earlier answers',
            ),
          const SizedBox(width: 6),
        ],
      ),
      body: Column(
        children: [
          _ProgressStrip(
            session: session,
            busyLabel: controller.busy ? controller.busyLabel : null,
          ),
          Expanded(
            child: SingleChildScrollView(
              controller: _scrollController,
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              padding: const EdgeInsets.fromLTRB(20, 18, 20, 26),
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 760),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (controller.error != null) ...[
                        ErrorNotice(
                          error: controller.error!,
                          onRetry: _retryFor(session),
                          retryLabel: _retryLabel(session),
                          onDismiss: controller.clearError,
                        ),
                        const SizedBox(height: 14),
                      ],
                      if (controller.error?.isNetwork == true) ...[
                        const InfoBanner(
                          icon: Icons.save_outlined,
                          message: 'Your typed answer is stored on this device. Nothing you wrote was discarded.',
                        ),
                        const SizedBox(height: 14),
                      ],
                      if (session.notice != null) ...[
                        InfoBanner(
                          icon: Icons.auto_awesome_outlined,
                          message: session.notice!,
                        ),
                        const SizedBox(height: 16),
                      ],
                      if (session.currentQuestion != null)
                        _questionCard(session),
                      if (session.currentQuestion == null &&
                          !session.noMoreQuestions &&
                          session.status != 'completed' &&
                          session.results?.isCompleted != true)
                        _preparingCard(controller),
                      if (session.awaitingEvaluation)
                        _pendingAnswerCard(session, controller),
                      if (session.lastEvaluation != null)
                        _evaluationCard(session),
                      if (session.noMoreQuestions ||
                          session.status == 'completed')
                        _completionCard(session, controller),
                      if (session.turns.isNotEmpty) ...[
                        const SizedBox(height: 16),
                        OutlinedButton.icon(
                          onPressed: () => _showTranscript(session),
                          icon: const Icon(Icons.history_rounded),
                          label: Text(
                            'Review ${session.turns.length} earlier '
                            '${session.turns.length == 1 ? 'answer' : 'answers'}',
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              ),
            ),
          ),
          _bottomPanel(session, controller),
        ],
      ),
    );
  }

  Widget _preparingCard(InterviewController controller) {
    if (controller.busy) {
      return BusyInline(
        label: controller.busyLabel ?? 'Preparing your first question…',
      );
    }
    return EmptyState(
      icon: Icons.auto_awesome_rounded,
      title: 'Your interview is ready',
      message: 'Fetch the first question when you are ready. The interviewer will keep your previous answers in context.',
      action: FilledButton.icon(
        onPressed: _nextQuestion,
        icon: const Icon(Icons.arrow_forward_rounded),
        label: const Text('Get first question'),
      ),
    );
  }

  Widget _questionCard(MockInterviewSession session) {
    final question = session.currentQuestion;
    if (question == null) return const SizedBox.shrink();
    final isAnswered = session.lastEvaluation != null;
    return SurfaceCard(
      padding: const EdgeInsets.all(22),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const IconBadge(
                icon: Icons.record_voice_over_rounded,
                color: AppTheme.brand,
                size: 42,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      isAnswered ? 'YOUR LAST QUESTION' : 'INTERVIEWER',
                      style: Theme.of(context).textTheme.labelSmall?.copyWith(
                        letterSpacing: 1.4,
                        fontWeight: FontWeight.w800,
                        color: Theme.of(context).colorScheme.primary,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      isAnswered ? 'Answered' : 'Take your time',
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
              IconButton.filledTonal(
                onPressed: () => _speech.speak(question.question),
                icon: const Icon(Icons.volume_up_outlined, size: 20),
                tooltip: 'Read the question aloud',
              ),
            ],
          ),
          const SizedBox(height: 16),
          Text(
            '“${question.question}”',
            style: Theme.of(context).textTheme.titleLarge
                ?.copyWith(height: 1.5, fontWeight: FontWeight.w600),
          ),
        ],
      ),
    );
  }

  Widget _pendingAnswerCard(
    MockInterviewSession session,
    InterviewController controller,
  ) {
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _AnswerEcho(
            answer: session.lastAnswer ?? session.pendingAnswer?.answer ?? '',
          ),
          const SizedBox(height: 14),
          if (controller.busy)
            BusyInline(label: controller.busyLabel ?? 'Evaluating your answer…')
          else
            SurfaceCard(
              padding: const EdgeInsets.all(18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Your answer is saved',
                    style: Theme.of(context).textTheme.titleSmall,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Evaluation did not finish. Retrying is safe — the service returns the existing evaluation instead of creating a duplicate.',
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: Theme.of(context).colorScheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: controller.busy ? null : _retryEvaluation,
                    icon: const Icon(Icons.refresh_rounded),
                    label: const Text('Retry evaluation'),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _evaluationCard(MockInterviewSession session) {
    final evaluation = session.lastEvaluation;
    if (evaluation == null) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _AnswerEcho(answer: session.lastAnswer ?? ''),
          const SizedBox(height: 14),
          SurfaceCard(
            padding: const EdgeInsets.all(20),
            borderColor: AppTheme.success.withValues(alpha: 0.35),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const IconBadge(
                      icon: Icons.check_circle_outline_rounded,
                      color: AppTheme.success,
                      size: 40,
                    ),
                    const SizedBox(width: 12),
                    Text(
                      'Answer feedback',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: ScoreBar(
                        label: 'Technical',
                        score: evaluation.technicalScore,
                        max: 10,
                        color: AppTheme.brand,
                      ),
                    ),
                    const SizedBox(width: 18),
                    Expanded(
                      child: ScoreBar(
                        label: 'Communication',
                        score: evaluation.communicationScore,
                        max: 10,
                        color: AppTheme.mint,
                      ),
                    ),
                  ],
                ),
                if (evaluation.feedback != null &&
                    evaluation.feedback!.trim().isNotEmpty) ...[
                  const SizedBox(height: 16),
                  Text(
                    evaluation.feedback!,
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _completionCard(
    MockInterviewSession session,
    InterviewController controller,
  ) {
    final results = session.results;
    final hasReport = results?.isCompleted == true;
    return Padding(
      padding: const EdgeInsets.only(top: 16),
      child: SurfaceCard(
        padding: const EdgeInsets.all(22),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const IconBadge(
              icon: Icons.flag_rounded,
              color: AppTheme.success,
              size: 48,
            ),
            const SizedBox(height: 14),
            Text(
              'You reached the end.',
              style: Theme.of(context).textTheme.headlineSmall,
            ),
            const SizedBox(height: 6),
            Text(
              hasReport
                  ? 'Your report is ready. Review the scores, strengths and the next things to practise.'
                  : 'Your interview is complete. The final report may take a moment to prepare.',
              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
            if (controller.busy) ...[
              const SizedBox(height: 14),
              BusyInline(
                label: controller.busyLabel ?? 'Preparing your report…',
              ),
            ],
            const SizedBox(height: 16),
            if (hasReport)
              FilledButton.icon(
                onPressed: _openResults,
                icon: const Icon(Icons.insights_rounded),
                label: const Text('View interview report'),
              )
            else
              FilledButton.icon(
                onPressed: controller.busy ? null : _refreshResults,
                icon: const Icon(Icons.refresh_rounded),
                label: const Text('Retry report'),
              ),
          ],
        ),
      ),
    );
  }

  Widget _bottomPanel(
    MockInterviewSession session,
    InterviewController controller,
  ) {
    final scheme = Theme.of(context).colorScheme;
    Widget? content;
    if (session.hasOpenQuestion) {
      content = Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Text(
                'Your answer',
                style: Theme.of(context).textTheme.labelLarge,
              ),
              const Spacer(),
              if (_listening)
                const StatusPill(
                  label: 'Listening',
                  color: AppTheme.danger,
                  icon: Icons.mic_rounded,
                ),
            ],
          ),
          const SizedBox(height: 8),
          TextField(
            controller: _answerController,
            enabled: !controller.busy,
            minLines: 2,
            maxLines: 5,
            maxLength: 5000,
            textCapitalization: TextCapitalization.sentences,
            keyboardType: TextInputType.multiline,
            onChanged: controller.updateDraft,
            decoration: const InputDecoration(
              hintText: 'Type your answer, or dictate it…',
              counterStyle: TextStyle(fontSize: 11),
            ),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              IconButton.filledTonal(
                onPressed: controller.busy ? null : _toggleDictation,
                icon: Icon(
                  _listening ? Icons.stop_rounded : Icons.mic_none_rounded,
                ),
                tooltip: _listening ? 'Stop dictation' : 'Answer with voice',
                style: IconButton.styleFrom(
                  backgroundColor: _listening
                      ? AppTheme.danger.withValues(alpha: 0.16)
                      : null,
                  foregroundColor: _listening ? AppTheme.danger : null,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: ValueListenableBuilder<TextEditingValue>(
                  valueListenable: _answerController,
                  builder: (context, value, _) => FilledButton.icon(
                    onPressed: controller.busy || value.text.trim().isEmpty
                        ? null
                        : _submitAnswer,
                    icon: controller.busy
                        ? const SizedBox(
                            width: 17,
                            height: 17,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(Icons.send_rounded, size: 19),
                    label: Text(controller.busy ? 'Saving…' : 'Submit answer'),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            'Your draft is saved locally. Submitting sends your answer for AI evaluation.',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.labelSmall
                ?.copyWith(color: scheme.onSurfaceVariant),
          ),
        ],
      );
    } else if (session.awaitingEvaluation) {
      content = controller.busy
          ? BusyInline(label: controller.busyLabel ?? 'Evaluating your answer…')
          : OutlinedButton.icon(
              onPressed: _retryEvaluation,
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('Retry evaluation'),
            );
    } else if (session.lastEvaluation != null) {
      final reportReady = session.results?.isCompleted == true;
      final likelyFinished =
          session.questionCount > 0 &&
          session.answeredCount >= session.questionCount;
      content = FilledButton.icon(
        onPressed: controller.busy
            ? null
            : reportReady
            ? _openResults
            : _nextQuestion,
        icon: Icon(
          reportReady || likelyFinished
              ? Icons.insights_rounded
              : Icons.arrow_forward_rounded,
        ),
        label: Text(
          reportReady
              ? 'View interview report'
              : likelyFinished
              ? 'Finish & view report'
              : 'Next question',
        ),
      );
    } else if (session.noMoreQuestions || session.status == 'completed') {
      content = FilledButton.icon(
        onPressed: session.results?.isCompleted == true
            ? _openResults
            : (controller.busy ? null : _refreshResults),
        icon: const Icon(Icons.insights_rounded),
        label: Text(
          session.results?.isCompleted == true
              ? 'View interview report'
              : 'Retry report',
        ),
      );
    } else if (session.currentQuestion == null && !controller.busy) {
      content = OutlinedButton.icon(
        onPressed: _nextQuestion,
        icon: const Icon(Icons.play_arrow_rounded),
        label: const Text('Get first question'),
      );
    }

    if (content == null) return const SizedBox.shrink();
    return Container(
      decoration: BoxDecoration(
        color: Theme.of(context).brightness == Brightness.dark
            ? const Color(0xFF151515)
            : Colors.white,
        border: Border(top: BorderSide(color: scheme.outlineVariant)),
      ),
      padding: const EdgeInsets.fromLTRB(20, 14, 20, 14),
      child: SafeArea(
        top: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 760),
            child: content,
          ),
        ),
      ),
    );
  }

  VoidCallback? _retryFor(MockInterviewSession session) {
    if (session.awaitingEvaluation) return _retryEvaluation;
    if (session.noMoreQuestions) return _refreshResults;
    if (session.currentQuestion == null) return _nextQuestion;
    return null;
  }

  String _retryLabel(MockInterviewSession session) {
    if (session.awaitingEvaluation) return 'Retry evaluation';
    if (session.noMoreQuestions) return 'Retry report';
    return 'Try again';
  }

  void _showTranscript(MockInterviewSession session) {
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
                        'Earlier answers',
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
                        const SizedBox(height: 10),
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

class _ProgressStrip extends StatelessWidget {
  const _ProgressStrip({required this.session, this.busyLabel});

  final MockInterviewSession session;
  final String? busyLabel;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final displayNumber = session.lastEvaluation == null
        ? session.answeredCount + 1
        : session.answeredCount;
    final total = session.questionCount;
    final position = total > 0
        ? 'Question ${displayNumber.clamp(1, total)} of $total'
        : 'Question ${displayNumber.clamp(1, 999)}';
    return Container(
      padding: const EdgeInsets.fromLTRB(20, 2, 20, 14),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 760),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      busyLabel ??
                          (session.results?.isCompleted == true
                              ? 'Interview complete'
                              : position),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.labelMedium?.copyWith(
                        color: scheme.onSurfaceVariant,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  StatusPill(
                    label: session.results?.isCompleted == true
                        ? 'Completed'
                        : statusLabel(session.status),
                    color: session.results?.isCompleted == true
                        ? AppTheme.success
                        : statusColor(context, session.status),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              ClipRRect(
                borderRadius: BorderRadius.circular(99),
                child: LinearProgressIndicator(
                  value: session.progress,
                  minHeight: 6,
                  backgroundColor: scheme.outlineVariant.withValues(
                    alpha: 0.35,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _AnswerEcho extends StatelessWidget {
  const _AnswerEcho({required this.answer});

  final String answer;

  @override
  Widget build(BuildContext context) {
    if (answer.trim().isEmpty) return const SizedBox.shrink();
    return SurfaceCard(
      padding: const EdgeInsets.all(16),
      backgroundColor: Theme.of(context).colorScheme.primary
          .withValues(alpha: 0.055),
      borderColor: Theme.of(context).colorScheme.primary
          .withValues(alpha: 0.16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'YOUR ANSWER',
            style: Theme.of(context).textTheme.labelSmall?.copyWith(
              letterSpacing: 1.3,
              fontWeight: FontWeight.w800,
              color: Theme.of(context).colorScheme.primary,
            ),
          ),
          const SizedBox(height: 7),
          Text(answer, style: Theme.of(context).textTheme.bodyMedium),
        ],
      ),
    );
  }
}
