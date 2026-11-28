import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../data/models/course.dart';
import '../../domain/learning_controller.dart';
import '../../ui/widgets/app_components.dart';
import 'course_visuals.dart';
import 'lesson_screen.dart';

class CourseDetailScreen extends StatelessWidget {
  const CourseDetailScreen({super.key, required this.courseId});

  final String courseId;

  @override
  Widget build(BuildContext context) {
    final course = context.read<CourseCatalog>().courseById(courseId);
    if (course == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Course')),
        body: Padding(
          padding: const EdgeInsets.all(20),
          child: Center(
            child: EmptyState(
              icon: Icons.menu_book_outlined,
              title: 'Course not found',
              message: 'This course is not part of the bundled library.',
              action: FilledButton(
                onPressed: () => Navigator.of(context).pop(),
                child: const Text('Go back'),
              ),
            ),
          ),
        ),
      );
    }
    final learning = context.watch<LearningController>();
    final completed = learning.completedInCourse(course.id);
    final bookmarked = learning.isCourseBookmarked(course.id);
    final accent = courseColor(course.category);
    final progress = course.lessons.isEmpty
        ? 0.0
        : (completed / course.lessons.length).clamp(0.0, 1.0).toDouble();
    final nextLesson = course.lessons.firstWhere(
      (lesson) => !learning.isLessonComplete(lesson.key),
      orElse: () =>
          course.lessons.isEmpty ? _placeholderLesson : course.lessons.first,
    );

    return Scaffold(
      appBar: AppBar(
        title: Text(course.category),
        actions: [
          IconButton(
            onPressed: () => learning.toggleBookmark(course.id),
            icon: Icon(
              bookmarked
                  ? Icons.bookmark_rounded
                  : Icons.bookmark_border_rounded,
            ),
            tooltip: bookmarked ? 'Remove bookmark' : 'Bookmark course',
          ),
          const SizedBox(width: 6),
        ],
      ),
      body: AppScrollView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 30),
        children: [
          Container(
            padding: const EdgeInsets.all(22),
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [
                  accent.withValues(alpha: 0.2),
                  accent.withValues(alpha: 0.05),
                ],
              ),
              borderRadius: BorderRadius.circular(26),
              border: Border.all(color: accent.withValues(alpha: 0.24)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    IconBadge(icon: courseIcon(course.category), color: accent),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        course.category.toUpperCase(),
                        style: Theme.of(context).textTheme.labelSmall?.copyWith(
                          color: accent,
                          letterSpacing: 1.3,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                    TagPill(label: course.level),
                  ],
                ),
                const SizedBox(height: 16),
                Text(
                  course.title,
                  style: Theme.of(context).textTheme.headlineMedium
                      ?.copyWith(fontSize: 25),
                ),
                const SizedBox(height: 10),
                Text(
                  course.description,
                  style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                  ),
                ),
                const SizedBox(height: 16),
                Wrap(
                  spacing: 7,
                  runSpacing: 7,
                  children: [
                    TagPill(label: '${course.lessons.length} lessons'),
                    TagPill(label: '${course.minutes} min'),
                    TagPill(label: '$completed complete'),
                  ],
                ),
                const SizedBox(height: 16),
                ClipRRect(
                  borderRadius: BorderRadius.circular(99),
                  child: LinearProgressIndicator(
                    value: progress,
                    minHeight: 8,
                    color: accent,
                    backgroundColor: accent.withValues(alpha: 0.15),
                  ),
                ),
                if (course.lessons.isNotEmpty) ...[
                  const SizedBox(height: 16),
                  FilledButton.icon(
                    onPressed: () => _openLesson(context, course, nextLesson),
                    icon: Icon(
                      completed == course.lessons.length
                          ? Icons.replay_rounded
                          : Icons.play_arrow_rounded,
                    ),
                    label: Text(
                      completed == 0
                          ? 'Start course'
                          : completed == course.lessons.length
                          ? 'Review a lesson'
                          : 'Continue lesson ${completed + 1}',
                    ),
                  ),
                ],
              ],
            ),
          ),
          const SectionHeader(title: 'Lessons'),
          for (var index = 0; index < course.lessons.length; index++) ...[
            _LessonRow(
              lesson: course.lessons[index],
              number: index + 1,
              complete: learning.isLessonComplete(course.lessons[index].key),
              accent: accent,
              onTap: () => _openLesson(context, course, course.lessons[index]),
            ),
            const SizedBox(height: 9),
          ],
          if (course.resources.isNotEmpty) ...[
            const SectionHeader(title: 'Further reading'),
            for (final resource in course.resources) ...[
              SurfaceCard(
                onTap: () => _openResource(context, resource),
                padding: const EdgeInsets.all(15),
                radius: 18,
                child: Row(
                  children: [
                    IconBadge(
                      icon: Icons.open_in_new_rounded,
                      color: accent,
                      size: 38,
                    ),
                    const SizedBox(width: 11),
                    Expanded(
                      child: Text(
                        resource.title,
                        style: Theme.of(context).textTheme.bodyMedium
                            ?.copyWith(fontWeight: FontWeight.w600),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 8),
            ],
          ],
          const SizedBox(height: 14),
          Text(
            'Course progress and notes are stored only on this device.',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.labelSmall?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
        ],
      ),
    );
  }

  void _openLesson(BuildContext context, Course course, CourseLesson lesson) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => LessonScreen(course: course, lesson: lesson),
      ),
    );
  }

  Future<void> _openResource(
    BuildContext context,
    CourseResource resource,
  ) async {
    final messenger = ScaffoldMessenger.of(context);
    final uri = Uri.tryParse(resource.url);
    var opened = false;
    if (uri != null) {
      try {
        opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
      } catch (_) {
        opened = false;
      }
    }
    if (!opened) {
      messenger.showSnackBar(
        const SnackBar(
          content: Text('That resource link could not be opened.'),
        ),
      );
    }
  }
}

const _placeholderLesson = CourseLesson(
  id: '',
  key: '',
  title: '',
  summary: '',
  steps: [],
  example: '',
  exercise: '',
  questions: [],
  minutes: 0,
);

class _LessonRow extends StatelessWidget {
  const _LessonRow({
    required this.lesson,
    required this.number,
    required this.complete,
    required this.accent,
    required this.onTap,
  });

  final CourseLesson lesson;
  final int number;
  final bool complete;
  final Color accent;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Semantics(
      button: true,
      label:
          'Lesson $number, ${lesson.title}, ${complete ? 'complete' : 'not complete'}',
      child: SurfaceCard(
        onTap: onTap,
        padding: const EdgeInsets.all(15),
        radius: 18,
        backgroundColor: complete ? accent.withValues(alpha: 0.05) : null,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 34,
              height: 34,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: complete
                    ? accent.withValues(alpha: 0.16)
                    : scheme.surfaceContainerHighest,
                borderRadius: BorderRadius.circular(11),
              ),
              child: complete
                  ? Icon(Icons.check_rounded, size: 19, color: accent)
                  : Text(
                      '$number',
                      style: Theme.of(context).textTheme.labelMedium
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    lesson.title,
                    style: Theme.of(context).textTheme.titleSmall
                        ?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    '${lesson.minutes} min · ${lesson.questions.length} practice questions',
                    style: Theme.of(context).textTheme.bodySmall
                        ?.copyWith(color: scheme.onSurfaceVariant),
                  ),
                  if (complete) ...[
                    const SizedBox(height: 4),
                    Text(
                      'Complete',
                      style: Theme.of(context).textTheme.labelSmall?.copyWith(
                        color: accent,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            Icon(
              Icons.chevron_right_rounded,
              size: 20,
              color: scheme.onSurfaceVariant,
            ),
          ],
        ),
      ),
    );
  }
}
