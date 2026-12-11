import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../core/voice/voice_service.dart';
import '../../data/models/course.dart';
import '../../domain/learning_controller.dart';
import '../../ui/widgets/app_components.dart';
import '../courses/course_detail_screen.dart';

class PracticeQuestionScreen extends StatefulWidget {
  const PracticeQuestionScreen({super.key, required this.question});

  final CourseQuestion question;

  @override
  State<PracticeQuestionScreen> createState() => _PracticeQuestionScreenState();
}

class _PracticeQuestionScreenState extends State<PracticeQuestionScreen> {
  late final LearningController _learning;
  late final TextEditingController _answer;
  Timer? _saveTimer;
  bool _saved = false;

  @override
  void initState() {
    super.initState();
    _learning = context.read<LearningController>();
    _answer = TextEditingController(
      text: _learning.answerFor(widget.question.id),
    );
    _saved = _answer.text.trim().isNotEmpty;
  }

  @override
  void dispose() {
    _saveTimer?.cancel();
    final latest = _answer.text;
    final id = widget.question.id;
    if (_learning.answerFor(id) != latest) {
      Future<void>.microtask(() => _learning.savePracticeAnswer(id, latest));
    }
    _answer.dispose();
    super.dispose();
  }

  void _onAnswerChanged(String value) {
    _saveTimer?.cancel();
    setState(() => _saved = false);
    _saveTimer = Timer(const Duration(milliseconds: 450), () {
      _learning.savePracticeAnswer(widget.question.id, value);
      if (mounted) setState(() => _saved = true);
    });
  }

  Future<void> _clearAnswer() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Clear this answer?'),
        content: const Text(
          'Your practice answer will be removed from this device.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Keep it'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Clear answer'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    _saveTimer?.cancel();
    _answer.clear();
    _learning.savePracticeAnswer(widget.question.id, '');
    setState(() => _saved = false);
  }

  @override
  Widget build(BuildContext context) {
    final catalog = context.read<CourseCatalog>();
    final course = catalog.courseById(widget.question.courseId);
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Practice question'),
        actions: [
          if (_answer.text.trim().isNotEmpty)
            IconButton(
              onPressed: _clearAnswer,
              icon: const Icon(Icons.delete_outline_rounded),
              tooltip: 'Clear answer',
            ),
          const SizedBox(width: 6),
        ],
      ),
      body: AppScrollView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 30),
        children: [
          Wrap(
            spacing: 7,
            runSpacing: 7,
            children: [
              TagPill(label: widget.question.category),
              TagPill(label: widget.question.courseTitle),
            ],
          ),
          const SizedBox(height: 16),
          SurfaceCard(
            padding: const EdgeInsets.all(22),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const IconBadge(icon: Icons.forum_outlined, size: 44),
                    const Spacer(),
                    IconButton.filledTonal(
                      onPressed: () => context
                          .read<SpeechSynthesisService>()
                          .speak(widget.question.text),
                      icon: const Icon(Icons.volume_up_outlined, size: 20),
                      tooltip: 'Read the question aloud',
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Text(
                  widget.question.text,
                  style: Theme.of(context).textTheme.headlineSmall
                      ?.copyWith(height: 1.4),
                ),
                const SizedBox(height: 12),
                Text(
                  'Focus · ${widget.question.focus}',
                  style: Theme.of(context).textTheme.labelMedium?.copyWith(
                    color: scheme.primary,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
          ),
          const SectionHeader(title: 'A useful structure'),
          SurfaceCard(
            padding: const EdgeInsets.all(18),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.route_rounded, size: 22),
                const SizedBox(width: 11),
                Expanded(
                  child: Text(
                    widget.question.guide,
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                ),
              ],
            ),
          ),
          const SectionHeader(title: 'Your answer'),
          TextField(
            controller: _answer,
            onChanged: _onAnswerChanged,
            minLines: 6,
            maxLines: 12,
            maxLength: 5000,
            textCapitalization: TextCapitalization.sentences,
            keyboardType: TextInputType.multiline,
            decoration: const InputDecoration(
              hintText: 'Say it out loud first, then write the version you would actually give…',
              alignLabelWithHint: true,
            ),
          ),
          Row(
            children: [
              Icon(
                _saved ? Icons.check_circle_rounded : Icons.save_outlined,
                size: 16,
                color: _saved ? scheme.primary : scheme.onSurfaceVariant,
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  _saved ? 'Saved on this device' : 'Saving as you write',
                  style: Theme.of(context).textTheme.labelSmall
                      ?.copyWith(color: scheme.onSurfaceVariant),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          const InfoBanner(
            icon: Icons.lock_outline_rounded,
            message: 'This is self-guided practice. Your answer is not sent for AI scoring and stays in local storage on this device.',
          ),
          if (course != null) ...[
            const SizedBox(height: 20),
            OutlinedButton.icon(
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => CourseDetailScreen(courseId: course.id),
                ),
              ),
              icon: const Icon(Icons.menu_book_outlined),
              label: Text('Open ${course.title}'),
            ),
          ],
        ],
      ),
    );
  }
}
