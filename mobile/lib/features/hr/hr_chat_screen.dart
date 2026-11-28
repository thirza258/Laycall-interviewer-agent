import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../core/theme/app_theme.dart';
import '../../data/models/hr_interview.dart';
import '../../domain/hr_controller.dart';
import '../../ui/widgets/app_components.dart';
import 'hr_setup_screen.dart';

class HrChatScreen extends StatefulWidget {
  const HrChatScreen({super.key, required this.sessionId});

  final String sessionId;

  @override
  State<HrChatScreen> createState() => _HrChatScreenState();
}

class _HrChatScreenState extends State<HrChatScreen>
    with WidgetsBindingObserver {
  final _composer = TextEditingController();
  final _composerFocus = FocusNode();
  final _scroll = ScrollController();
  late final HrController _hr;
  String? _loadedSessionId;
  int _lastTurnCount = 0;
  bool _wasComplete = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _hr = context.read<HrController>();
    _hr.addListener(_onHrChanged);
    final current = _hr.session;
    if (current?.id == widget.sessionId) {
      _adoptSession(current!, initial: true);
    } else {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _openSession();
      });
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _hr.removeListener(_onHrChanged);
    _hr.flushDraft();
    _composer.dispose();
    _composerFocus.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      _hr.flushDraft();
    }
  }

  Future<void> _openSession() async {
    final opened = await _hr.openSession(widget.sessionId);
    if (!mounted || !opened) return;
    final current = _hr.session;
    if (current != null) _adoptSession(current, initial: true);
  }

  void _onHrChanged() {
    final current = _hr.session;
    if (current == null || !mounted) return;
    if (_loadedSessionId != current.id) {
      _adoptSession(current, initial: false);
      return;
    }
    final newlyComplete = current.isCompleted && !_wasComplete;
    final grew = current.turns.length != _lastTurnCount;
    _lastTurnCount = current.turns.length;
    _wasComplete = current.isCompleted;
    if (grew || newlyComplete) {
      if (current.isCompleted && _composer.text.isNotEmpty) {
        _composer.clear();
      }
      WidgetsBinding.instance.addPostFrameCallback((_) => _scrollToEnd());
    }
  }

  void _adoptSession(HrSession session, {required bool initial}) {
    _loadedSessionId = session.id;
    _lastTurnCount = session.turns.length;
    _wasComplete = session.isCompleted;
    final draftText = _hr.draft.text;
    if (_composer.text != draftText) {
      _composer.value = TextEditingValue(
        text: draftText,
        selection: TextSelection.collapsed(offset: draftText.length),
      );
    }
    if (initial) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _scrollToEnd());
    }
  }

  void _scrollToEnd() {
    if (!_scroll.hasClients) return;
    _scroll.animateTo(
      _scroll.position.maxScrollExtent,
      duration: const Duration(milliseconds: 380),
      curve: Curves.easeOutCubic,
    );
  }

  Future<void> _ask() async {
    final text = _composer.text.trim();
    if (text.isEmpty || _hr.busy) return;
    FocusScope.of(context).unfocus();
    final before = _hr.session?.turns.length ?? 0;
    await _hr.ask(text);
    if (!mounted) return;
    final after = _hr.session?.turns.length ?? 0;
    if (after > before && _hr.draft.text.isEmpty) {
      _composer.clear();
    } else if (_hr.draft.text.isNotEmpty &&
        _hr.draft.text != _composer.text &&
        _composer.text.trim().isEmpty) {
      _composer.text = _hr.draft.text;
    }
    _scrollToEnd();
  }

  Future<void> _finish() async {
    final session = _hr.session;
    if (session == null || _hr.busy || session.turns.isEmpty) return;
    FocusScope.of(context).unfocus();
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Finish and get feedback?'),
        content: const Text(
          'You will not be able to ask this candidate more questions after finishing. '
          'Feedback focuses on your interviewing technique.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Keep going'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Finish'),
          ),
        ],
      ),
    );
    if (!mounted || confirmed != true) return;
    await _hr.finish();
    if (mounted) _scrollToEnd();
  }

  Future<void> _reload() async {
    await _hr.reloadSession();
    if (!mounted) return;
    final current = _hr.session;
    if (current != null) _adoptSession(current, initial: false);
  }

  void _useSuggestion(String suggestion) {
    _composer.value = TextEditingValue(
      text: suggestion,
      selection: TextSelection.collapsed(offset: suggestion.length),
    );
    _hr.updateDraft(suggestion);
    _composerFocus.requestFocus();
  }

  Future<void> _startNew() async {
    await _hr.clearActiveSession();
    if (!mounted) return;
    Navigator.of(context).pushReplacement(
      MaterialPageRoute<void>(builder: (_) => const HrSetupScreen()),
    );
  }

  @override
  Widget build(BuildContext context) {
    final hr = context.watch<HrController>();
    final session = hr.session?.id == widget.sessionId ? hr.session : null;
    if (session == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('HR interview')),
        body: Padding(
          padding: const EdgeInsets.all(20),
          child: Center(
            child: hr.busy
                ? BusyInline(label: hr.busyLabel ?? 'Loading the conversation…')
                : EmptyState(
                    icon: Icons.cloud_off_outlined,
                    title: 'This conversation is not available',
                    message: hr.error?.message ?? 'The saved HR session could not be loaded. Check your connection and try again.',
                    action: FilledButton.icon(
                      onPressed: _openSession,
                      icon: const Icon(Icons.refresh_rounded),
                      label: const Text('Retry'),
                    ),
                  ),
          ),
        ),
      );
    }

    final scheme = Theme.of(context).colorScheme;
    final complete = session.isCompleted;
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Interview with ${session.profile.name}',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: Theme.of(context).textTheme.titleMedium,
            ),
            Text(
              '${session.profile.role} · ${_hrLevelLabel(session.profile.level)}',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: Theme.of(context).textTheme.labelSmall
                  ?.copyWith(color: scheme.onSurfaceVariant),
            ),
          ],
        ),
        actions: [
          StatusPill(
            label: complete
                ? 'Complete'
                : '${session.turns.length}/${session.maxTurns}',
            color: complete ? AppTheme.success : AppTheme.mint,
          ),
          const SizedBox(width: 12),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            child: ListView(
              controller: _scroll,
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
              children: [
                _CandidateCard(profile: session.profile),
                const SizedBox(height: 18),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        'CONVERSATION',
                        style: Theme.of(context).textTheme.labelSmall?.copyWith(
                          letterSpacing: 1.5,
                          fontWeight: FontWeight.w800,
                          color: scheme.primary,
                        ),
                      ),
                    ),
                    Text(
                      '${session.turns.length} of ${session.maxTurns} questions',
                      style: Theme.of(context).textTheme.labelSmall
                          ?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                if (session.turns.isEmpty)
                  _EmptyConversation(profile: session.profile)
                else
                  for (
                    var index = 0;
                    index < session.turns.length;
                    index++
                  ) ...[
                    _QuestionBubble(
                      question: session.turns[index].question,
                      number: index + 1,
                    ),
                    const SizedBox(height: 8),
                    _AnswerBubble(
                      name: session.profile.name,
                      answer: session.turns[index].answer,
                    ),
                    const SizedBox(height: 18),
                  ],
                if (hr.busy &&
                    hr.busyLabel?.startsWith('Waiting for') == true) ...[
                  _QuestionBubble(
                    question: _composer.text.trim().isEmpty
                        ? 'Your question'
                        : _composer.text.trim(),
                    number: session.turns.length + 1,
                  ),
                  const SizedBox(height: 8),
                  _ThinkingBubble(name: session.profile.name),
                  const SizedBox(height: 18),
                ],
                if (hr.error != null) ...[
                  ErrorNotice(
                    error: hr.error!,
                    onRetry: hr.error!.isConflict ? _reload : null,
                    retryLabel: 'Reload conversation',
                    onDismiss: hr.clearError,
                  ),
                  const SizedBox(height: 16),
                ],
                if (hr.busy &&
                    hr.busyLabel?.startsWith('Reviewing') == true) ...[
                  BusyInline(label: hr.busyLabel!),
                  const SizedBox(height: 16),
                ],
                if (!complete && !hr.busy && !session.isAtLimit)
                  _Suggestions(
                    suggestions: _suggestions(session),
                    onSelected: _useSuggestion,
                  ),
                if (complete) ...[
                  if (session.feedback != null)
                    _InterviewerReport(
                      feedback: session.feedback!,
                      profile: session.profile,
                    )
                  else
                    SurfaceCard(
                      padding: const EdgeInsets.all(18),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Feedback is not ready yet',
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                          const SizedBox(height: 5),
                          Text(
                            'The conversation is complete. The interviewer review can be retried safely.',
                            style: Theme.of(context).textTheme.bodyMedium
                                ?.copyWith(color: scheme.onSurfaceVariant),
                          ),
                          const SizedBox(height: 12),
                          FilledButton.icon(
                            onPressed: hr.busy ? null : _finish,
                            icon: const Icon(Icons.refresh_rounded),
                            label: const Text('Retry feedback'),
                          ),
                        ],
                      ),
                    ),
                ],
              ],
            ),
          ),
          _composerBar(session, hr),
        ],
      ),
    );
  }

  Widget _composerBar(HrSession session, HrController hr) {
    final scheme = Theme.of(context).colorScheme;
    final complete = session.isCompleted;
    final atLimit = session.isAtLimit;
    final pendingRetry = hr.draft.isPendingRequest;
    return Container(
      decoration: BoxDecoration(
        color: Theme.of(context).brightness == Brightness.dark
            ? const Color(0xFF111526)
            : Colors.white,
        border: Border(top: BorderSide(color: scheme.outlineVariant)),
      ),
      padding: const EdgeInsets.fromLTRB(20, 12, 20, 12),
      child: SafeArea(
        top: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 820),
            child: complete
                ? FilledButton.icon(
                    onPressed: _startNew,
                    icon: const Icon(Icons.person_add_alt_1_rounded),
                    label: const Text('Practice with another candidate'),
                  )
                : atLimit
                ? Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(
                        'You have reached the 30-question limit.',
                        style: Theme.of(context).textTheme.bodySmall
                            ?.copyWith(color: scheme.onSurfaceVariant),
                      ),
                      const SizedBox(height: 8),
                      FilledButton.icon(
                        onPressed: hr.busy ? null : _finish,
                        icon: const Icon(Icons.rate_review_rounded),
                        label: const Text('Finish & get feedback'),
                      ),
                    ],
                  )
                : Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      TextField(
                        controller: _composer,
                        focusNode: _composerFocus,
                        enabled: !hr.busy,
                        minLines: 1,
                        maxLines: 4,
                        maxLength: 2000,
                        keyboardType: TextInputType.multiline,
                        textCapitalization: TextCapitalization.sentences,
                        onChanged: hr.updateDraft,
                        decoration: InputDecoration(
                          hintText: 'Ask ${session.profile.name} a question…',
                          counterText: '',
                          suffixIcon: pendingRetry
                              ? Tooltip(
                                  message:
                                      'A retry will reuse the same request ID.',
                                  child: Icon(
                                    Icons.replay_rounded,
                                    size: 19,
                                    color: scheme.primary,
                                  ),
                                )
                              : null,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          TextButton.icon(
                            onPressed: hr.busy || session.turns.isEmpty
                                ? null
                                : _finish,
                            icon: const Icon(Icons.flag_outlined, size: 18),
                            label: const Text('Finish'),
                          ),
                          const Spacer(),
                          FilledButton.icon(
                            onPressed: hr.busy ? null : _ask,
                            icon: hr.busy
                                ? const SizedBox(
                                    width: 16,
                                    height: 16,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                      color: Colors.white,
                                    ),
                                  )
                                : const Icon(Icons.send_rounded, size: 18),
                            label: Text(
                              hr.busy
                                  ? 'Waiting…'
                                  : pendingRetry
                                  ? 'Retry question'
                                  : 'Ask candidate',
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
          ),
        ),
      ),
    );
  }

  List<String> _suggestions(HrSession session) {
    if (session.turns.isEmpty) {
      return [
        'Tell me about yourself and your experience as a ${session.profile.role}.',
        for (final skill in session.profile.skills.take(2))
          'Tell me about a project where you used $skill. What was your contribution?',
      ];
    }
    final skill = session.profile.skills.isEmpty
        ? 'your work'
        : session.profile.skills[session.turns.length %
              session.profile.skills.length];
    return [
      'What was your specific contribution, and how did you measure the outcome?',
      'What would you do differently if you faced that situation again?',
      'How have you applied $skill in your work?',
    ];
  }
}

String _hrLevelLabel(String level) => switch (level) {
  'junior' => 'Junior',
  'senior' => 'Senior',
  _ => 'Mid-level',
};

class _CandidateCard extends StatelessWidget {
  const _CandidateCard({required this.profile});

  final HrCandidateProfile profile;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return SurfaceCard(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              CircleAvatar(
                radius: 25,
                backgroundColor: AppTheme.mint.withValues(alpha: 0.16),
                child: Text(
                  profile.name.isEmpty
                      ? 'A'
                      : profile.name.trim().substring(0, 1).toUpperCase(),
                  style: Theme.of(context).textTheme.titleLarge?.copyWith(
                    color: AppTheme.mint,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      profile.name,
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${profile.role} · ${_hrLevelLabel(profile.level)}',
                      style: Theme.of(context).textTheme.bodySmall
                          ?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                  ],
                ),
              ),
              const StatusPill(
                label: 'AI candidate',
                color: AppTheme.mint,
                icon: Icons.smart_toy_outlined,
              ),
            ],
          ),
          if (profile.skills.isNotEmpty) ...[
            const SizedBox(height: 14),
            Wrap(
              spacing: 7,
              runSpacing: 7,
              children: [
                for (final skill in profile.skills) TagPill(label: skill),
              ],
            ),
          ],
          if (profile.background.trim().isNotEmpty) ...[
            const SizedBox(height: 12),
            Text(
              profile.background,
              style: Theme.of(context).textTheme.bodySmall
                  ?.copyWith(color: scheme.onSurfaceVariant, height: 1.5),
            ),
          ],
        ],
      ),
    );
  }
}

class _EmptyConversation extends StatelessWidget {
  const _EmptyConversation({required this.profile});

  final HrCandidateProfile profile;

  @override
  Widget build(BuildContext context) {
    return SurfaceCard(
      padding: const EdgeInsets.all(22),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const IconBadge(icon: Icons.forum_outlined, size: 46),
          const SizedBox(height: 14),
          Text(
            'Your candidate is ready.',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 5),
          Text(
            'Introduce yourself or open with a question about ${profile.name}’s experience. You set the pace.',
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
        ],
      ),
    );
  }
}

class _QuestionBubble extends StatelessWidget {
  const _QuestionBubble({required this.question, required this.number});

  final String question;
  final int number;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Align(
      alignment: Alignment.centerRight,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 560),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Text(
              'YOU · QUESTION $number',
              style: Theme.of(context).textTheme.labelSmall?.copyWith(
                letterSpacing: 1.1,
                fontWeight: FontWeight.w700,
                color: scheme.primary,
              ),
            ),
            const SizedBox(height: 5),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: scheme.primary.withValues(alpha: 0.12),
                borderRadius: const BorderRadius.only(
                  topLeft: Radius.circular(18),
                  topRight: Radius.circular(18),
                  bottomLeft: Radius.circular(18),
                  bottomRight: Radius.circular(5),
                ),
                border: Border.all(
                  color: scheme.primary.withValues(alpha: 0.16),
                ),
              ),
              child: Text(
                question,
                style: Theme.of(context).textTheme.bodyMedium,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _AnswerBubble extends StatelessWidget {
  const _AnswerBubble({required this.name, required this.answer});

  final String name;
  final String answer;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Align(
      alignment: Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 600),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            CircleAvatar(
              radius: 16,
              backgroundColor: AppTheme.mint.withValues(alpha: 0.16),
              child: Text(
                name.isEmpty ? 'A' : name.trim().substring(0, 1).toUpperCase(),
                style: Theme.of(context).textTheme.labelMedium?.copyWith(
                  color: AppTheme.mint,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
            const SizedBox(width: 9),
            Flexible(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '$name · AI CANDIDATE',
                    style: Theme.of(context).textTheme.labelSmall?.copyWith(
                      letterSpacing: 1.1,
                      fontWeight: FontWeight.w700,
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 5),
                  Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: Theme.of(context).brightness == Brightness.dark
                          ? const Color(0xFF171D31)
                          : const Color(0xFFF3F3FA),
                      borderRadius: const BorderRadius.only(
                        topLeft: Radius.circular(5),
                        topRight: Radius.circular(18),
                        bottomLeft: Radius.circular(18),
                        bottomRight: Radius.circular(18),
                      ),
                      border: Border.all(
                        color: scheme.outlineVariant.withValues(alpha: 0.6),
                      ),
                    ),
                    child: Text(
                      answer,
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ThinkingBubble extends StatelessWidget {
  const _ThinkingBubble({required this.name});

  final String name;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      liveRegion: true,
      label: '$name is thinking',
      child: Row(
        children: [
          const SizedBox(width: 41),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            decoration: BoxDecoration(
              color: Theme.of(context).colorScheme.surfaceContainerHighest,
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const SizedBox(
                  width: 15,
                  height: 15,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
                const SizedBox(width: 10),
                Text(
                  '$name is thinking…',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Suggestions extends StatelessWidget {
  const _Suggestions({required this.suggestions, required this.onSelected});

  final List<String> suggestions;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 4, bottom: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Need a starting point?',
            style: Theme.of(context).textTheme.labelSmall?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final suggestion in suggestions)
                ActionChip(
                  label: Text(
                    suggestion,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                  onPressed: () => onSelected(suggestion),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _InterviewerReport extends StatelessWidget {
  const _InterviewerReport({required this.feedback, required this.profile});

  final InterviewerFeedback feedback;
  final HrCandidateProfile profile;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final covered = feedback.coveredSkills
        .map((skill) => skill.toLowerCase())
        .toSet();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: 4),
        SurfaceCard(
          padding: const EdgeInsets.all(22),
          borderColor: AppTheme.success.withValues(alpha: 0.3),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'YOUR INTERVIEWER FEEDBACK',
                style: Theme.of(context).textTheme.labelSmall?.copyWith(
                  letterSpacing: 1.5,
                  fontWeight: FontWeight.w800,
                  color: AppTheme.success,
                ),
              ),
              const SizedBox(height: 8),
              Text(
                'A moment to reflect.',
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              const SizedBox(height: 10),
              Text(
                feedback.summary,
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              const SizedBox(height: 18),
              Row(
                children: [
                  Expanded(
                    child: ScoreBar(
                      label: 'Question quality',
                      score: feedback.questionQuality,
                      max: 10,
                      color: AppTheme.brand,
                    ),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: ScoreBar(
                      label: 'Follow-ups',
                      score: feedback.followUpQuality,
                      max: 10,
                      color: AppTheme.mint,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              Text(
                '${feedback.coveredSkills.length} of ${profile.skills.length} skills explored',
                style: Theme.of(context).textTheme.labelMedium
                    ?.copyWith(color: scheme.onSurfaceVariant),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        _FeedbackList(
          title: 'What worked well',
          icon: Icons.thumb_up_outlined,
          color: AppTheme.success,
          items: feedback.strengths,
        ),
        const SizedBox(height: 12),
        _FeedbackList(
          title: 'Try next time',
          icon: Icons.trending_up_rounded,
          color: AppTheme.warning,
          items: feedback.improvements,
        ),
        const SizedBox(height: 12),
        SurfaceCard(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Skill coverage',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 10),
              for (final skill in profile.skills)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Row(
                    children: [
                      Icon(
                        covered.contains(skill.toLowerCase())
                            ? Icons.check_circle_rounded
                            : Icons.radio_button_unchecked_rounded,
                        size: 18,
                        color: covered.contains(skill.toLowerCase())
                            ? AppTheme.success
                            : scheme.onSurfaceVariant,
                      ),
                      const SizedBox(width: 8),
                      Expanded(child: Text(skill)),
                      Text(
                        covered.contains(skill.toLowerCase())
                            ? 'Explored'
                            : 'Not explored',
                        style: Theme.of(context).textTheme.labelSmall?.copyWith(
                          color: covered.contains(skill.toLowerCase())
                              ? AppTheme.success
                              : scheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          ),
        ),
        if (feedback.suggestedQuestions.isNotEmpty) ...[
          const SizedBox(height: 12),
          _FeedbackList(
            title: 'Questions for your next interview',
            icon: Icons.lightbulb_outline_rounded,
            color: AppTheme.brand,
            items: feedback.suggestedQuestions,
          ),
        ],
        const SizedBox(height: 10),
        Text(
          'AI feedback on your interviewing technique, based on this practice conversation.',
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.labelSmall
              ?.copyWith(color: scheme.onSurfaceVariant),
        ),
      ],
    );
  }
}

class _FeedbackList extends StatelessWidget {
  const _FeedbackList({
    required this.title,
    required this.icon,
    required this.color,
    required this.items,
  });

  final String title;
  final IconData icon;
  final Color color;
  final List<String> items;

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
