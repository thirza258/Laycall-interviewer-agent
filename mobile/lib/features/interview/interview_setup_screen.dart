import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../core/theme/app_theme.dart';
import '../../data/models/picked_resume.dart';
import '../../domain/interview_controller.dart';
import '../../ui/widgets/app_components.dart';
import 'interview_screen.dart';

class InterviewSetupScreen extends StatefulWidget {
  const InterviewSetupScreen({super.key});

  @override
  State<InterviewSetupScreen> createState() => _InterviewSetupScreenState();
}

class _InterviewSetupScreenState extends State<InterviewSetupScreen> {
  final _formKey = GlobalKey<FormState>();
  final _roleController = TextEditingController();
  final _jobDescriptionController = TextEditingController();
  PickedResume? _resume;
  String? _fileError;
  bool _pickingFile = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.read<InterviewController>().clearError();
    });
  }

  @override
  void dispose() {
    _roleController.dispose();
    _jobDescriptionController.dispose();
    super.dispose();
  }

  Future<void> _pickResume() async {
    if (_pickingFile) return;
    setState(() {
      _pickingFile = true;
      _fileError = null;
    });
    try {
      final file = await FilePicker.pickFile(
        type: FileType.custom,
        allowedExtensions: const ['pdf', 'docx'],
      );
      if (!mounted) return;
      if (file == null) {
        setState(() => _pickingFile = false);
        return;
      }
      final knownLength = await file.length();
      if (!mounted) return;
      final sizeError = PickedResume.validate(file.name, knownLength ?? 1);
      if (knownLength != null && knownLength > PickedResume.maxBytes) {
        setState(() {
          _fileError = sizeError ?? 'Resumes must be 10 MB or smaller.';
          _resume = null;
          _pickingFile = false;
        });
        return;
      }
      final bytes = await file.readAsBytes();
      if (!mounted) return;
      final error = PickedResume.validate(file.name, bytes.length);
      if (error != null) {
        setState(() {
          _fileError = error;
          _resume = null;
          _pickingFile = false;
        });
        return;
      }
      setState(() {
        _resume = PickedResume(
          name: file.name,
          bytes: bytes,
          contentType: PickedResume.contentTypeFor(file.name),
        );
        _fileError = null;
        _pickingFile = false;
      });
    } catch (_) {
      if (mounted) {
        setState(() {
          _fileError = 'The document picker could not open. Please try again.';
          _pickingFile = false;
        });
      }
    }
  }

  Future<void> _startInterview() async {
    final controller = context.read<InterviewController>();
    if (controller.busy) return;
    if (!_formKey.currentState!.validate()) return;
    if (_resume == null) {
      setState(() => _fileError = 'Choose a PDF or DOCX résumé.');
      return;
    }

    if (controller.hasActiveSession) {
      final replace = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Start a new interview?'),
          content: const Text(
            'This device can continue only the latest mock interview. '
            'Starting now will make this new session the active one.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(dialogContext).pop(false),
              child: const Text('Keep current'),
            ),
            FilledButton(
              onPressed: () => Navigator.of(dialogContext).pop(true),
              child: const Text('Start new'),
            ),
          ],
        ),
      );
      if (!mounted || replace != true) return;
    }

    final started = await controller.startInterview(
      role: _roleController.text.trim(),
      jobDescription: _jobDescriptionController.text.trim(),
      resume: _resume!,
    );
    if (!mounted) return;
    if (started) {
      await Navigator.of(context).pushReplacement(
        MaterialPageRoute<void>(builder: (_) => const InterviewScreen()),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final controller = context.watch<InterviewController>();
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: const Text('New mock interview')),
      body: AppScrollView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
        children: [
          const PageHeading(
            eyebrow: 'Set the scene',
            title: 'What are you preparing for?',
            subtitle: 'Your résumé and the job description shape the questions. The role name is for your own dashboard.',
          ),
          Form(
            key: _formKey,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const _FieldLabel('Target role'),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _roleController,
                  textInputAction: TextInputAction.next,
                  textCapitalization: TextCapitalization.words,
                  maxLength: 80,
                  decoration: const InputDecoration(
                    hintText: 'e.g. Backend Engineer',
                    counterText: '',
                  ),
                  validator: (value) {
                    if (value == null || value.trim().isEmpty) {
                      return 'Add the role you are preparing for.';
                    }
                    return null;
                  },
                ),
                const SizedBox(height: 20),
                const _FieldLabel('Job description'),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _jobDescriptionController,
                  minLines: 6,
                  maxLines: 10,
                  keyboardType: TextInputType.multiline,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: const InputDecoration(
                    hintText: 'Paste the responsibilities, requirements and outcomes from the job post…',
                    alignLabelWithHint: true,
                  ),
                  validator: (value) {
                    final text = value?.trim() ?? '';
                    if (text.length < 10) {
                      return 'Paste at least a short job description (10 characters).';
                    }
                    return null;
                  },
                ),
                const SizedBox(height: 20),
                const _FieldLabel('Résumé'),
                const SizedBox(height: 8),
                if (_resume == null)
                  SurfaceCard(
                    padding: const EdgeInsets.all(20),
                    borderColor: _fileError != null ? scheme.error : null,
                    child: Column(
                      children: [
                        Icon(
                          Icons.upload_file_rounded,
                          size: 34,
                          color: scheme.primary,
                        ),
                        const SizedBox(height: 10),
                        Text(
                          'PDF or DOCX · up to 10 MB',
                          style: Theme.of(context).textTheme.titleSmall,
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Select the résumé an interviewer would read.',
                          textAlign: TextAlign.center,
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(color: scheme.onSurfaceVariant),
                        ),
                        const SizedBox(height: 14),
                        OutlinedButton.icon(
                          onPressed: _pickingFile || controller.busy
                              ? null
                              : _pickResume,
                          icon: _pickingFile
                              ? const SizedBox(
                                  width: 16,
                                  height: 16,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                  ),
                                )
                              : const Icon(Icons.folder_open_rounded),
                          label: Text(
                            _pickingFile ? 'Opening picker…' : 'Choose résumé',
                          ),
                        ),
                      ],
                    ),
                  )
                else
                  SurfaceCard(
                    padding: const EdgeInsets.all(16),
                    child: Row(
                      children: [
                        const IconBadge(
                          icon: Icons.description_outlined,
                          color: AppTheme.mint,
                          size: 42,
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                _resume!.name,
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: Theme.of(context).textTheme.titleSmall
                                    ?.copyWith(fontWeight: FontWeight.w700),
                              ),
                              const SizedBox(height: 3),
                              Text(
                                _formatBytes(_resume!.size),
                                style: Theme.of(context).textTheme.bodySmall
                                    ?.copyWith(color: scheme.onSurfaceVariant),
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          onPressed: controller.busy
                              ? null
                              : () => setState(() => _resume = null),
                          icon: const Icon(Icons.close_rounded),
                          tooltip: 'Remove résumé',
                        ),
                      ],
                    ),
                  ),
                if (_fileError != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    _fileError!,
                    style: Theme.of(context).textTheme.bodySmall
                        ?.copyWith(color: scheme.error),
                  ),
                ],
                const SizedBox(height: 14),
                const InfoBanner(
                  icon: Icons.shield_outlined,
                  message:
                      'Your résumé is uploaded to the Laycall service to extract its text and prepare questions. '
                      'It is not sent anywhere else by this app, and no file copy is kept on your device after upload.',
                ),
                if (controller.error != null) ...[
                  const SizedBox(height: 14),
                  ErrorNotice(error: controller.error!),
                ],
                if (controller.busy) ...[
                  const SizedBox(height: 16),
                  BusyInline(
                    label: controller.busyLabel ?? 'Preparing your interview…',
                  ),
                ],
                const SizedBox(height: 24),
                FilledButton.icon(
                  onPressed: controller.busy ? null : _startInterview,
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
                    controller.busy ? 'Starting…' : 'Start interview',
                  ),
                ),
                const SizedBox(height: 12),
                Text(
                  'Question generation may take a moment. Keep the app open while your résumé is processed.',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodySmall
                      ?.copyWith(color: scheme.onSurfaceVariant),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _formatBytes(int bytes) {
    if (bytes < 1024 * 1024) return '${(bytes / 1024).round()} KB';
    return '${(bytes / 1024 / 1024).toStringAsFixed(1)} MB';
  }
}

class _FieldLabel extends StatelessWidget {
  const _FieldLabel(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Text(
      text,
      style: Theme.of(context).textTheme.labelLarge
          ?.copyWith(fontWeight: FontWeight.w700),
    );
  }
}
