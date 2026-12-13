import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../core/theme/app_theme.dart';
import '../../core/voice/voice_service.dart';
import '../../data/models/course.dart';
import '../../domain/learning_controller.dart';
import '../../ui/widgets/app_components.dart';
import '../questions/practice_question_screen.dart';
import 'course_visuals.dart';

class LessonScreen extends StatefulWidget {
  const LessonScreen({super.key, required this.course, required this.lesson});

  final Course course;
  final CourseLesson lesson;

  @override
  State<LessonScreen> createState() => _LessonScreenState();
}

class _LessonScreenState extends State<LessonScreen> {
  late final LearningController _learning;
  late final TextEditingController _notes;
  Timer? _saveTimer;

  @override
  void initState() {
    super.initState();
    _learning = context.read<LearningController>();
    _notes = TextEditingController(text: _learning.noteFor(widget.lesson.key));
  }

  @override
  void dispose() {
    _saveTimer?.cancel();
    final latest = _notes.text;
    final key = widget.lesson.key;
    if (_learning.noteFor(key) != latest) {
      Future<void>.microtask(() => _learning.saveNote(key, latest));
    }
    _notes.dispose();
    super.dispose();
  }

  void _onNoteChanged(String value) {
    _saveTimer?.cancel();
    _saveTimer = Timer(const Duration(milliseconds: 450), () {
      _learning.saveNote(widget.lesson.key, value);
    });
  }

  @override
  Widget build(BuildContext context) {
    final learning = context.watch<LearningController>();
    final lesson = widget.lesson;
    final complete = learning.isLessonComplete(lesson.key);
    final accent = courseColor(widget.course.category);
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Lesson')),
      body: AppScrollView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 30),
        children: [
          Row(
            children: [
              TagPill(label: widget.course.category),
              const SizedBox(width: 6),
              TagPill(label: '${lesson.minutes} min read'),
              const Spacer(),
              if (complete)
                const StatusPill(
                  label: 'Complete',
                  color: Color(0xFF3DD68C),
                  icon: Icons.check_rounded,
                ),
            ],
          ),
          const SizedBox(height: 14),
          Text(lesson.title, style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 10),
          Text(
            lesson.summary,
            style: Theme.of(context).textTheme.bodyLarge
                ?.copyWith(color: scheme.onSurfaceVariant, height: 1.65),
          ),
          const SizedBox(height: 12),
          Align(
            alignment: Alignment.centerLeft,
            child: OutlinedButton.icon(
              onPressed: () {
                final speech = context.read<SpeechSynthesisService>();
                speech.speak(
                  '${lesson.title}. ${lesson.summary} '
                  '${lesson.steps.asMap().entries.map((entry) => 'Step ${entry.key + 1}. ${entry.value}').join(' ')}',
                );
              },
              icon: const Icon(Icons.volume_up_outlined, size: 18),
              label: const Text('Listen to lesson'),
            ),
          ),
          if (lesson.steps.isNotEmpty) ...[
            const SectionHeader(title: 'How to do it'),
            SurfaceCard(
              padding: const EdgeInsets.all(18),
              child: Column(
                children: [
                  for (var index = 0; index < lesson.steps.length; index++)
                    Padding(
                      padding: EdgeInsets.only(
                        bottom: index == lesson.steps.length - 1 ? 0 : 14,
                      ),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Container(
                            width: 26,
                            height: 26,
                            alignment: Alignment.center,
                            decoration: BoxDecoration(
                              color: accent.withValues(alpha: 0.14),
                              borderRadius: BorderRadius.circular(9),
                            ),
                            child: Text(
                              '${index + 1}',
                              style: Theme.of(context).textTheme.labelSmall
                                  ?.copyWith(
                                    color: accent,
                                    fontWeight: FontWeight.w800,
                                  ),
                            ),
                          ),
                          const SizedBox(width: 11),
                          Expanded(
                            child: Text(
                              lesson.steps[index],
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ],
          if (lesson.example.trim().isNotEmpty) ...[
            const SectionHeader(title: 'What it sounds like'),
            SurfaceCard(
              padding: const EdgeInsets.all(18),
              backgroundColor: accent.withValues(alpha: 0.055),
              borderColor: accent.withValues(alpha: 0.18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.format_quote_rounded, color: accent, size: 26),
                  const SizedBox(height: 7),
                  Text(
                    lesson.example,
                    style: Theme.of(context).textTheme.bodyMedium
                        ?.copyWith(height: 1.65, fontStyle: FontStyle.italic),
                  ),
                ],
              ),
            ),
          ],
          if (lesson.exercise.trim().isNotEmpty) ...[
            const SectionHeader(title: 'Your exercise'),
            SurfaceCard(
              padding: const EdgeInsets.all(18),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  IconBadge(
                    icon: Icons.edit_note_rounded,
                    color: AppTheme.warning,
                    size: 40,
                  ),
                  const SizedBox(width: 11),
                  Expanded(
                    child: Text(
                      lesson.exercise,
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ),
                ],
              ),
            ),
          ],
          if (lesson.questions.isNotEmpty) ...[
            const SectionHeader(title: 'Practice questions'),
            for (final question in lesson.questions) ...[
              SurfaceCard(
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => PracticeQuestionScreen(question: question),
                  ),
                ),
                padding: const EdgeInsets.all(16),
                radius: 18,
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            question.text,
                            style: Theme.of(context).textTheme.titleSmall
                                ?.copyWith(
                                  fontWeight: FontWeight.w600,
                                  height: 1.4,
                                ),
                          ),
                          const SizedBox(height: 5),
                          Text(
                            'Focus · ${question.focus}',
                            style: Theme.of(context).textTheme.labelSmall
                                ?.copyWith(color: scheme.onSurfaceVariant),
                          ),
                        ],
                      ),
                    ),
                    Icon(
                      Icons.arrow_forward_rounded,
                      size: 18,
                      color: scheme.onSurfaceVariant,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 8),
            ],
          ],
          const SectionHeader(title: 'Your notes'),
          TextField(
            controller: _notes,
            onChanged: _onNoteChanged,
            minLines: 4,
            maxLines: 8,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(
              hintText: 'Capture a story, a metric or something to try next…',
              alignLabelWithHint: true,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            'Notes stay on this device and are not sent to the interview service.',
            style: Theme.of(context).textTheme.labelSmall
                ?.copyWith(color: scheme.onSurfaceVariant),
          ),
          const SizedBox(height: 24),
          FilledButton.icon(
            onPressed: () {
              _saveTimer?.cancel();
              _learning.saveNote(lesson.key, _notes.text);
              _learning.toggleLesson(lesson.key);
            },
            style: FilledButton.styleFrom(
              backgroundColor: complete ? scheme.secondaryContainer : null,
              foregroundColor: complete ? scheme.onSecondaryContainer : null,
            ),
            icon: Icon(complete ? Icons.undo_rounded : Icons.check_rounded),
            label: Text(
              complete ? 'Mark as not complete' : 'Mark lesson complete',
            ),
          ),
          const SizedBox(height: 10),
          Text(
            complete ? 'Completed lessons can be revisited at any time.' : 'Your course progress is saved locally as soon as you mark this complete.',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.labelSmall
                ?.copyWith(color: scheme.onSurfaceVariant),
          ),
        ],
      ),
    );
  }
}
