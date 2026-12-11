import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../data/models/course.dart';
import '../../domain/learning_controller.dart';
import '../../ui/widgets/app_components.dart';
import 'course_detail_screen.dart';
import 'course_visuals.dart';

class CoursesScreen extends StatefulWidget {
  const CoursesScreen({super.key});

  @override
  State<CoursesScreen> createState() => _CoursesScreenState();
}

class _CoursesScreenState extends State<CoursesScreen> {
  final _search = TextEditingController();
  String? _category;
  bool _savedOnly = false;

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final catalog = context.read<CourseCatalog>();
    final learning = context.watch<LearningController>();
    var courses = catalog.searchCourses(_search.text, category: _category);
    if (_savedOnly) {
      courses = courses
          .where((course) => learning.isCourseBookmarked(course.id))
          .toList();
    }
    final scheme = Theme.of(context).colorScheme;
    return SafeArea(
      bottom: false,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 20, 20, 0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const PageHeading(
                  eyebrow: 'Library',
                  title: 'Interview academy.',
                  subtitle: '30 courses, 90 lessons and 180 guided questions. Download once; study anywhere.',
                ),
                TextField(
                  controller: _search,
                  onChanged: (_) => setState(() {}),
                  decoration: InputDecoration(
                    hintText: 'Search courses, lessons or questions',
                    prefixIcon: const Icon(Icons.search_rounded),
                    suffixIcon: _search.text.isEmpty
                        ? null
                        : IconButton(
                            onPressed: () {
                              _search.clear();
                              setState(() {});
                            },
                            icon: const Icon(Icons.close_rounded),
                            tooltip: 'Clear search',
                          ),
                  ),
                ),
                const SizedBox(height: 12),
                SizedBox(
                  height: 38,
                  child: ListView(
                    scrollDirection: Axis.horizontal,
                    children: [
                      _FilterChip(
                        label: 'All',
                        selected: _category == null && !_savedOnly,
                        onSelected: () => setState(() {
                          _category = null;
                          _savedOnly = false;
                        }),
                      ),
                      for (final category in catalog.categories) ...[
                        const SizedBox(width: 8),
                        _FilterChip(
                          label: category,
                          selected: _category == category,
                          onSelected: () => setState(() {
                            _category = _category == category ? null : category;
                            _savedOnly = false;
                          }),
                        ),
                      ],
                      const SizedBox(width: 8),
                      _FilterChip(
                        label: 'Saved',
                        icon: Icons.bookmark_border_rounded,
                        selected: _savedOnly,
                        onSelected: () => setState(() {
                          _savedOnly = !_savedOnly;
                          _category = null;
                        }),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Text(
                      '${courses.length} ${courses.length == 1 ? 'course' : 'courses'}',
                      style: Theme.of(context).textTheme.labelMedium
                          ?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                    const Spacer(),
                    if (learning.completedLessonCount > 0)
                      Text(
                        '${learning.completedLessonCount} lessons complete',
                        style: Theme.of(context).textTheme.labelSmall?.copyWith(
                          color: scheme.primary,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 4),
              ],
            ),
          ),
          Expanded(
            child: courses.isEmpty
                ? ListView(
                    padding: const EdgeInsets.fromLTRB(20, 18, 20, 30),
                    children: [
                      EmptyState(
                        icon: _savedOnly
                            ? Icons.bookmark_outline_rounded
                            : Icons.search_off_rounded,
                        title: _savedOnly
                            ? 'No saved courses yet'
                            : 'No matches',
                        message: _savedOnly
                            ? 'Bookmark a course from its page and it will appear here.'
                            : 'Try a broader topic or clear the filters.',
                        action: OutlinedButton(
                          onPressed: () => setState(() {
                            _category = null;
                            _savedOnly = false;
                            _search.clear();
                          }),
                          child: const Text('Show all courses'),
                        ),
                      ),
                    ],
                  )
                : ListView.builder(
                    padding: const EdgeInsets.fromLTRB(20, 14, 20, 30),
                    itemCount: courses.length,
                    itemBuilder: (context, index) {
                      final course = courses[index];
                      final completed = learning.completedInCourse(course.id);
                      return Center(
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 820),
                          child: Padding(
                            padding: const EdgeInsets.only(bottom: 10),
                            child: _CourseCard(
                              course: course,
                              completedLessons: completed,
                              bookmarked: learning.isCourseBookmarked(
                                course.id,
                              ),
                              onBookmark: () =>
                                  learning.toggleBookmark(course.id),
                              onTap: () => Navigator.of(context).push(
                                MaterialPageRoute<void>(
                                  builder: (_) =>
                                      CourseDetailScreen(courseId: course.id),
                                ),
                              ),
                            ),
                          ),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}

class _FilterChip extends StatelessWidget {
  const _FilterChip({
    required this.label,
    required this.selected,
    required this.onSelected,
    this.icon,
  });

  final String label;
  final bool selected;
  final VoidCallback onSelected;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return ChoiceChip(
      label: Text(label),
      selected: selected,
      onSelected: (_) => onSelected(),
      avatar: icon == null ? null : Icon(icon, size: 16),
      showCheckmark: false,
    );
  }
}

class _CourseCard extends StatelessWidget {
  const _CourseCard({
    required this.course,
    required this.completedLessons,
    required this.bookmarked,
    required this.onBookmark,
    required this.onTap,
  });

  final Course course;
  final int completedLessons;
  final bool bookmarked;
  final VoidCallback onBookmark;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final accent = courseColor(course.category);
    final scheme = Theme.of(context).colorScheme;
    final progress = course.lessons.isEmpty
        ? 0.0
        : (completedLessons / course.lessons.length).clamp(0.0, 1.0).toDouble();
    return SurfaceCard(
      onTap: onTap,
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              IconBadge(
                icon: courseIcon(course.category),
                color: accent,
                size: 46,
              ),
              const SizedBox(width: 13),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      course.category.toUpperCase(),
                      style: Theme.of(context).textTheme.labelSmall?.copyWith(
                        color: accent,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 1.1,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      course.title,
                      style: Theme.of(context).textTheme.titleMedium
                          ?.copyWith(height: 1.3),
                    ),
                  ],
                ),
              ),
              IconButton(
                onPressed: onBookmark,
                icon: Icon(
                  bookmarked
                      ? Icons.bookmark_rounded
                      : Icons.bookmark_border_rounded,
                  color: bookmarked ? accent : scheme.onSurfaceVariant,
                  size: 21,
                ),
                tooltip: bookmarked ? 'Remove bookmark' : 'Bookmark course',
                visualDensity: VisualDensity.compact,
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            course.description,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: Theme.of(context).textTheme.bodySmall
                ?.copyWith(color: scheme.onSurfaceVariant, height: 1.5),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              TagPill(label: course.level),
              TagPill(label: '${course.lessons.length} lessons'),
              TagPill(label: '${course.minutes} min'),
            ],
          ),
          if (completedLessons > 0) ...[
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(99),
                    child: LinearProgressIndicator(
                      value: progress,
                      minHeight: 5,
                      color: accent,
                      backgroundColor: scheme.outlineVariant.withValues(
                        alpha: 0.35,
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                Text(
                  '$completedLessons/${course.lessons.length}',
                  style: Theme.of(context).textTheme.labelSmall
                      ?.copyWith(color: accent, fontWeight: FontWeight.w700),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
