import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_theme.dart';

IconData courseIcon(String category) => switch (category) {
  'Foundations' => Icons.explore_outlined,
  'Behavioral' => Icons.psychology_outlined,
  'Interview formats' => Icons.view_agenda_outlined,
  'Technical' => Icons.terminal_rounded,
  'Role paths' => Icons.route_outlined,
  'Career moves' => Icons.trending_up_rounded,
  _ => Icons.auto_stories_outlined,
};

Color courseColor(String category) => switch (category) {
  'Foundations' => AppTheme.brand,
  'Behavioral' => AppTheme.mint,
  'Interview formats' => AppTheme.warning,
  'Technical' => const Color(0xFF5AA9FF),
  'Role paths' => const Color(0xFFB58CFF),
  'Career moves' => AppTheme.success,
  _ => AppTheme.brand,
};
