import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../core/theme/app_theme.dart';
import '../../data/models/hr_interview.dart';
import '../../domain/hr_controller.dart';
import '../../ui/widgets/app_components.dart';
import 'hr_chat_screen.dart';

const _presets = [
  (
    role: 'Software engineer',
    skills: ['JavaScript', 'React', 'Problem solving'],
  ),
  (
    role: 'Product manager',
    skills: ['Product strategy', 'Prioritization', 'Stakeholder communication'],
  ),
  (
    role: 'Data analyst',
    skills: ['SQL', 'Data visualization', 'Analytical thinking'],
  ),
  (
    role: 'Customer success manager',
    skills: [
      'Customer communication',
      'Conflict resolution',
      'Account management',
    ],
  ),
];

class HrSetupScreen extends StatefulWidget {
  const HrSetupScreen({super.key});

  @override
  State<HrSetupScreen> createState() => _HrSetupScreenState();
}

class _HrSetupScreenState extends State<HrSetupScreen> {
  final _nameController = TextEditingController(text: 'Alex Morgan');
  final _roleController = TextEditingController();
  final _skillsController = TextEditingController();
  final _backgroundController = TextEditingController();
  final _skillsFocus = FocusNode();
  final List<String> _skills = [];
  String _level = 'mid';
  String? _skillError;
  String? _formError;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.read<HrController>().clearError();
    });
  }

  @override
  void dispose() {
    _nameController.dispose();
    _roleController.dispose();
    _skillsController.dispose();
    _backgroundController.dispose();
    _skillsFocus.dispose();
    super.dispose();
  }

  void _applyPreset(String role, List<String> skills) {
    setState(() {
      _roleController.text = role;
      _skills
        ..clear()
        ..addAll(skills);
      _skillsController.clear();
      _skillError = null;
    });
  }

  void _addSkills({bool fromSubmit = false}) {
    final raw = _skillsController.text;
    final additions = raw
        .split(RegExp(r'[,\n]'))
        .map((item) => item.trim())
        .where((item) => item.isNotEmpty)
        .toList();
    if (additions.isEmpty) {
      if (fromSubmit) return;
      setState(() => _skillError = 'Type a skill first.');
      return;
    }
    final next = [..._skills];
    for (final skill in additions) {
      if (skill.length > 60) {
        setState(() => _skillError = 'Each skill can be up to 60 characters.');
        return;
      }
      if (!next.any((item) => item.toLowerCase() == skill.toLowerCase())) {
        next.add(skill);
      }
    }
    if (next.length > 12) {
      setState(() => _skillError = 'Use up to 12 skills.');
      return;
    }
    setState(() {
      _skills
        ..clear()
        ..addAll(next);
      _skillsController.clear();
      _skillError = null;
    });
  }

  void _removeSkill(String skill) {
    setState(() => _skills.remove(skill));
  }

  Future<void> _start() async {
    final controller = context.read<HrController>();
    if (controller.busy) return;
    FocusScope.of(context).unfocus();
    if (_skillsController.text.trim().isNotEmpty) {
      _addSkills(fromSubmit: true);
      if (_skillsController.text.trim().isNotEmpty) return;
    }
    final name = _nameController.text.trim();
    final role = _roleController.text.trim();
    final background = _backgroundController.text.trim();
    final error = switch ((name.isEmpty, role.length < 2, _skills.isEmpty)) {
      (true, _, _) => 'Add a candidate name.',
      (_, true, _) => 'Add a target role of at least 2 characters.',
      (_, _, true) => 'Add at least one skill for the candidate.',
      _ => null,
    };
    if (error != null) {
      setState(() => _formError = error);
      return;
    }
    setState(() => _formError = null);

    final started = await controller.createSession(
      HrCandidateProfile(
        name: name,
        role: role,
        level: _level,
        skills: List.unmodifiable(_skills),
        background: background,
      ),
    );
    if (!mounted) return;
    final session = controller.session;
    if (started && session != null) {
      await Navigator.of(context).pushReplacement(
        MaterialPageRoute<void>(
          builder: (_) => HrChatScreen(sessionId: session.id),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final controller = context.watch<HrController>();
    final scheme = Theme.of(context).colorScheme;
    final active = controller.session;
    return Scaffold(
      appBar: AppBar(title: const Text('HR interview practice')),
      body: AppScrollView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 30),
        children: [
          if (active != null) ...[
            SurfaceCard(
              onTap: controller.busy
                  ? null
                  : () => Navigator.of(context).push(
                      MaterialPageRoute<void>(
                        builder: (_) => HrChatScreen(sessionId: active.id),
                      ),
                    ),
              padding: const EdgeInsets.all(16),
              child: Row(
                children: [
                  const IconBadge(
                    icon: Icons.forum_outlined,
                    color: AppTheme.mint,
                    size: 40,
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          active.isCompleted
                              ? 'Review your last HR interview'
                              : 'Continue with ${active.profile.name}',
                          style: Theme.of(context).textTheme.titleSmall
                              ?.copyWith(fontWeight: FontWeight.w700),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          '${active.profile.role} · ${active.turns.length} questions',
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(color: scheme.onSurfaceVariant),
                        ),
                      ],
                    ),
                  ),
                  const Icon(Icons.arrow_forward_rounded, size: 19),
                ],
              ),
            ),
            const SizedBox(height: 18),
          ],
          const PageHeading(
            eyebrow: 'Take the interviewer’s seat',
            title: 'Meet your practice candidate.',
            subtitle: 'Build a fictional candidate, ask your own questions, and get feedback on how you interview.',
          ),
          SurfaceCard(
            padding: const EdgeInsets.all(18),
            backgroundColor: scheme.primary.withValues(alpha: 0.05),
            borderColor: scheme.primary.withValues(alpha: 0.14),
            child: Row(
              children: [
                const IconBadge(icon: Icons.swap_horiz_rounded, size: 42),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    'You are the HR interviewer. The AI plays the candidate and stays in character.',
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 20),
          SurfaceCard(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  'Start with a role preset',
                  style: Theme.of(context).textTheme.labelLarge,
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final preset in _presets)
                      ActionChip(
                        label: Text(preset.role),
                        onPressed: controller.busy
                            ? null
                            : () => _applyPreset(preset.role, preset.skills),
                      ),
                  ],
                ),
                const SizedBox(height: 20),
                _LabeledField(
                  label: 'Candidate name',
                  child: TextField(
                    controller: _nameController,
                    enabled: !controller.busy,
                    maxLength: 80,
                    textCapitalization: TextCapitalization.words,
                    decoration: const InputDecoration(
                      hintText: 'e.g. Alex Morgan',
                      counterText: '',
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                _LabeledField(
                  label: 'Target role',
                  child: TextField(
                    controller: _roleController,
                    enabled: !controller.busy,
                    maxLength: 120,
                    textCapitalization: TextCapitalization.sentences,
                    decoration: const InputDecoration(
                      hintText: 'e.g. Frontend engineer',
                      counterText: '',
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                _LabeledField(
                  label: 'Experience level',
                  child: SegmentedButton<String>(
                    segments: const [
                      ButtonSegment(value: 'junior', label: Text('Junior')),
                      ButtonSegment(value: 'mid', label: Text('Mid')),
                      ButtonSegment(value: 'senior', label: Text('Senior')),
                    ],
                    selected: {_level},
                    onSelectionChanged: controller.busy
                        ? null
                        : (selection) =>
                              setState(() => _level = selection.first),
                    showSelectedIcon: false,
                  ),
                ),
                const SizedBox(height: 16),
                _LabeledField(
                  label: 'Candidate skills · 1–12',
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Expanded(
                            child: TextField(
                              controller: _skillsController,
                              focusNode: _skillsFocus,
                              enabled: !controller.busy,
                              textInputAction: TextInputAction.done,
                              onSubmitted: (_) => _addSkills(),
                              maxLength: 60,
                              decoration: const InputDecoration(
                                hintText:
                                    'e.g. React, TypeScript, communication',
                                counterText: '',
                              ),
                            ),
                          ),
                          const SizedBox(width: 8),
                          SizedBox(
                            height: 56,
                            child: FilledButton(
                              onPressed: controller.busy ? null : _addSkills,
                              child: const Text('Add'),
                            ),
                          ),
                        ],
                      ),
                      if (_skillError != null) ...[
                        const SizedBox(height: 6),
                        Text(
                          _skillError!,
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(color: scheme.error),
                        ),
                      ],
                      if (_skills.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            for (final skill in _skills)
                              InputChip(
                                label: Text(skill),
                                onDeleted: controller.busy
                                    ? null
                                    : () => _removeSkill(skill),
                                deleteButtonTooltipMessage: 'Remove $skill',
                              ),
                          ],
                        ),
                      ],
                      const SizedBox(height: 4),
                      Text(
                        'Separate with commas or add one at a time.',
                        style: Theme.of(context).textTheme.labelSmall
                            ?.copyWith(color: scheme.onSurfaceVariant),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                _LabeledField(
                  label: 'Candidate background · optional',
                  child: TextField(
                    controller: _backgroundController,
                    enabled: !controller.busy,
                    minLines: 3,
                    maxLines: 5,
                    maxLength: 2000,
                    textCapitalization: TextCapitalization.sentences,
                    decoration: const InputDecoration(
                      hintText: 'e.g. Built dashboards at a small startup and is moving into a larger team.',
                      alignLabelWithHint: true,
                    ),
                  ),
                ),
                if (_formError != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    _formError!,
                    style: Theme.of(context).textTheme.bodySmall
                        ?.copyWith(color: scheme.error),
                  ),
                ],
                if (controller.error != null) ...[
                  const SizedBox(height: 14),
                  ErrorNotice(
                    error: controller.error!,
                    onDismiss: controller.clearError,
                  ),
                ],
                if (controller.busy) ...[
                  const SizedBox(height: 14),
                  BusyInline(
                    label: controller.busyLabel ?? 'Preparing the candidate…',
                  ),
                ],
                const SizedBox(height: 22),
                FilledButton.icon(
                  onPressed: controller.busy ? null : _start,
                  icon: controller.busy
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                            color: Colors.white,
                          ),
                        )
                      : const Icon(Icons.arrow_forward_rounded),
                  label: Text(
                    controller.busy
                        ? 'Preparing session…'
                        : 'Start HR interview',
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          const InfoBanner(
            icon: Icons.theater_comedy_outlined,
            message: 'Use fictional candidate details. HR feedback evaluates your question and follow-up technique, not the fictional person.',
          ),
        ],
      ),
    );
  }
}

class _LabeledField extends StatelessWidget {
  const _LabeledField({required this.label, required this.child});

  final String label;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          label,
          style: Theme.of(context).textTheme.labelLarge
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 8),
        child,
      ],
    );
  }
}
