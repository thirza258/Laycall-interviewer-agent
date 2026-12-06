import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/config/app_config.dart';
import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';
import '../../core/storage/app_store.dart';
import '../../core/theme/app_theme.dart';
import '../../core/utils/format.dart';
import '../../domain/auth_controller.dart';
import '../../domain/hr_controller.dart';
import '../../domain/interview_controller.dart';
import '../../domain/learning_controller.dart';
import '../../ui/widgets/app_components.dart';
import 'settings_controller.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final settings = context.watch<SettingsController>();
    final auth = context.watch<AuthController>();
    return AppScrollView(
      padding: const EdgeInsets.fromLTRB(20, 20, 20, 30),
      children: [
        const PageHeading(
          eyebrow: 'Settings',
          title: 'Your app, your data.',
          subtitle: 'Control the interface, check the service connection and remove anything stored on this device.',
        ),
        const SectionHeader(title: 'Account'),
        SurfaceCard(
          padding: const EdgeInsets.all(18),
          child: Row(
            children: [
              const IconBadge(icon: Icons.person_outline_rounded, size: 42),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      auth.user?.displayName ?? 'Candidate',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      auth.user?.email ?? 'Signed in',
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                    if (auth.user != null && !auth.user!.emailVerified) ...[
                      const SizedBox(height: 4),
                      Text(
                        'Email not verified — sensitive features are locked.',
                        style: Theme.of(context).textTheme.labelSmall
                            ?.copyWith(color: AppTheme.warning),
                      ),
                    ],
                  ],
                ),
              ),
              TextButton(
                onPressed: auth.busy ? null : auth.signOut,
                child: const Text('Sign out'),
              ),
            ],
          ),
        ),
        const SectionHeader(title: 'Appearance'),
        SurfaceCard(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Theme', style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 5),
              Text(
                'Choose how Laycall looks on this device.',
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: 14),
              SizedBox(
                width: double.infinity,
                child: SegmentedButton<AppThemePreference>(
                  segments: const [
                    ButtonSegment(
                      value: AppThemePreference.system,
                      label: Text('System'),
                      icon: Icon(Icons.brightness_auto_outlined),
                    ),
                    ButtonSegment(
                      value: AppThemePreference.light,
                      label: Text('Light'),
                      icon: Icon(Icons.light_mode_outlined),
                    ),
                    ButtonSegment(
                      value: AppThemePreference.dark,
                      label: Text('Dark'),
                      icon: Icon(Icons.dark_mode_outlined),
                    ),
                  ],
                  selected: {settings.themePreference},
                  onSelectionChanged: (selection) =>
                      settings.setThemePreference(selection.first),
                  showSelectedIcon: false,
                ),
              ),
            ],
          ),
        ),
        const SectionHeader(title: 'Connection'),
        SurfaceCard(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const IconBadge(icon: Icons.cloud_outlined, size: 40),
                  const SizedBox(width: 11),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Laycall API',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 2),
                        Text(
                          AppConfig.apiBaseUrl,
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(
                                color: Theme.of(context)
                                    .colorScheme
                                    .onSurfaceVariant,
                              ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              Text(
                'The app talks only to this public HTTPS service. No AI provider keys or storage credentials live in the app.',
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  height: 1.5,
                ),
              ),
              const SizedBox(height: 14),
              if (settings.checkingHealth)
                const BusyInline(label: 'Checking the service…')
              else if (settings.healthError != null)
                ErrorNotice(
                  error: settings.healthError!,
                  onRetry: settings.checkHealth,
                  retryLabel: 'Check again',
                )
              else if (settings.health != null) ...[
                Row(
                  children: [
                    StatusPill(
                      label: settings.health!.isHealthy
                          ? 'Connected'
                          : 'Reachable',
                      color: settings.health!.isHealthy
                          ? AppTheme.success
                          : AppTheme.warning,
                      icon: settings.health!.isHealthy
                          ? Icons.check_circle_outline_rounded
                          : Icons.info_outline_rounded,
                    ),
                    const SizedBox(width: 8),
                    Text(
                      'Environment · ${settings.health!.environment}',
                      style: Theme.of(context).textTheme.labelSmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
                if (settings.lastChecked != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    'Checked ${timeAgo(settings.lastChecked!)}',
                    style: Theme.of(context).textTheme.labelSmall?.copyWith(
                      color: Theme.of(context).colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ],
              const SizedBox(height: 12),
              OutlinedButton.icon(
                onPressed: settings.checkingHealth
                    ? null
                    : settings.checkHealth,
                icon: const Icon(Icons.wifi_tethering_rounded),
                label: Text(
                  settings.checkingHealth ? 'Checking…' : 'Check connection',
                ),
              ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: context.watch<InterviewController>().busy
                    ? null
                    : () async {
                        final success = await context
                            .read<InterviewController>()
                            .syncHistory();
                        if (!context.mounted) return;
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(
                            content: Text(
                              success ? 'Interview history synced.' : 'Could not sync history. Check your connection and try again.',
                            ),
                          ),
                        );
                      },
                icon: const Icon(Icons.sync_rounded),
                label: const Text('Sync interview history'),
              ),
              const SizedBox(height: 8),
              Text(
                'The endpoint is fixed when the app is built. Development builds can point at a local API.',
                style: Theme.of(context).textTheme.labelSmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        const SectionHeader(title: 'Privacy & local data'),
        const InfoBanner(
          icon: Icons.shield_outlined,
          message:
              'Résumé text, interview drafts, HR conversations, notes and learning progress can contain personal information. '
              'They are stored in this app’s private local storage and are never included in analytics.',
        ),
        const SizedBox(height: 10),
        _ActionTile(
          icon: Icons.mic_none_rounded,
          title: 'Clear interview drafts & history',
          subtitle: 'Removes the active mock interview, unsent answers and local interview history.',
          confirmTitle: 'Clear interview data?',
          confirmMessage:
              'Unsent drafts and the local list of mock interviews will be removed from this device. '
              'Completed server-side interviews are not deleted.',
          onConfirm: () async {
            await context.read<InterviewController>().clearLocalData();
          },
        ),
        const SizedBox(height: 8),
        _ActionTile(
          icon: Icons.forum_outlined,
          title: 'Clear HR conversations',
          subtitle: 'Removes cached HR conversations, drafts and session shortcuts from this device.',
          confirmTitle: 'Clear HR practice data?',
          confirmMessage: 'Local HR chat history and drafts will be removed. Server-side sessions are not deleted.',
          onConfirm: () async {
            await context.read<HrController>().clearLocalData();
          },
        ),
        const SizedBox(height: 8),
        _ActionTile(
          icon: Icons.school_outlined,
          title: 'Clear learning data',
          subtitle: 'Removes course progress, bookmarks, notes and self-guided practice answers.',
          confirmTitle: 'Clear learning data?',
          confirmMessage: 'Course completion, bookmarks, lesson notes and practice answers will be permanently removed from this device.',
          onConfirm: () async {
            context.read<LearningController>().clearLearningData();
          },
        ),
        const SizedBox(height: 8),
        _ActionTile(
          icon: Icons.delete_sweep_outlined,
          title: 'Clear all local data',
          subtitle: 'Removes every interview, HR and learning item saved by this app.',
          confirmTitle: 'Clear all local data?',
          confirmMessage:
              'This removes all interview drafts, HR conversation caches, learning progress, bookmarks, notes and practice answers from this device. '
              'It does not delete records already stored by the Laycall service.',
          danger: true,
          onConfirm: () async {
            final interviews = context.read<InterviewController>();
            final hr = context.read<HrController>();
            final learning = context.read<LearningController>();
            await interviews.clearLocalData();
            await hr.clearLocalData();
            learning.clearLearningData();
          },
        ),
        const SizedBox(height: 12),
        _LinkTile(
          icon: Icons.privacy_tip_outlined,
          title: 'Privacy policy',
          onTap: () => _openLink(context, AppConfig.privacyUrl),
        ),
        const SizedBox(height: 8),
        _LinkTile(
          icon: Icons.description_outlined,
          title: 'Terms of service',
          onTap: () => _openLink(context, AppConfig.termsUrl),
        ),
        const SectionHeader(title: 'About'),
        SurfaceCard(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const AppLogo(size: 40),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Laycall Interviewer',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 2),
                        Text(
                          'Version ${AppConfig.appVersion} · Android',
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(
                                color: Theme.of(context)
                                    .colorScheme
                                    .onSurfaceVariant,
                              ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              Text(
                'An interview practice companion for mock interviews, HR questioning technique and guided learning. '
                'It is an educational tool, not a hiring or assessment service.',
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  height: 1.55,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        Text(
          'Built for practice. No account required.',
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.labelSmall
              ?.copyWith(color: Theme.of(context).colorScheme.onSurfaceVariant),
        ),
      ],
    );
  }

  Future<void> _openLink(BuildContext context, String url) async {
    final messenger = ScaffoldMessenger.of(context);
    final uri = Uri.tryParse(url);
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
        const SnackBar(content: Text('That link could not be opened.')),
      );
    }
  }
}

class _ActionTile extends StatelessWidget {
  const _ActionTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.confirmTitle,
    required this.confirmMessage,
    required this.onConfirm,
    this.danger = false,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final String confirmTitle;
  final String confirmMessage;
  final Future<void> Function() onConfirm;
  final bool danger;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final color = danger ? scheme.error : scheme.primary;
    return SurfaceCard(
      onTap: () => _confirmAndRun(context),
      padding: const EdgeInsets.all(16),
      radius: 18,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          IconBadge(icon: icon, color: color, size: 40),
          const SizedBox(width: 11),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: Theme.of(context).textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.w700,
                    color: danger ? scheme.error : null,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  subtitle,
                  style: Theme.of(context).textTheme.bodySmall
                      ?.copyWith(color: scheme.onSurfaceVariant, height: 1.45),
                ),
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
    );
  }

  Future<void> _confirmAndRun(BuildContext context) async {
    final messenger = ScaffoldMessenger.of(context);
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(confirmTitle),
        content: Text(confirmMessage),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            style: danger
                ? FilledButton.styleFrom(
                    backgroundColor: Theme.of(dialogContext).colorScheme.error,
                    foregroundColor: Theme.of(dialogContext)
                        .colorScheme
                        .onError,
                  )
                : null,
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Clear'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    await onConfirm();
    messenger.showSnackBar(SnackBar(content: Text('$title — done.')));
  }
}

class _LinkTile extends StatelessWidget {
  const _LinkTile({
    required this.icon,
    required this.title,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return SurfaceCard(
      onTap: onTap,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      radius: 18,
      child: Row(
        children: [
          Icon(icon, size: 20, color: Theme.of(context).colorScheme.primary),
          const SizedBox(width: 12),
          Expanded(
            child: Text(title, style: Theme.of(context).textTheme.bodyMedium),
          ),
          Icon(
            Icons.open_in_new_rounded,
            size: 17,
            color: Theme.of(context).colorScheme.onSurfaceVariant,
          ),
        ],
      ),
    );
  }
}
