/// A user-safe API failure. Raw server bodies, stack traces and provider
/// details are never surfaced in the UI.
class ApiException implements Exception {
  const ApiException({
    required this.message,
    this.statusCode,
    this.detail,
    this.isNetwork = false,
    this.isTimeout = false,
  });

  final String message;
  final int? statusCode;
  final String? detail;
  final bool isNetwork;
  final bool isTimeout;

  bool get isUnauthorized => statusCode == 401;
  bool get isNotFound => statusCode == 404;
  bool get isConflict => statusCode == 409;
  bool get isRateLimited => statusCode == 429;

  factory ApiException.fromStatus(int statusCode, {String? detail}) {
    final clean = _cleanDetail(detail);
    final message = switch (statusCode) {
      400 => clean ?? 'That request could not be completed. Check your details and try again.',
      401 => 'Your session has expired. Please start again.',
      403 => 'Access to this request was denied.',
      404 => clean ?? 'That interview session could no longer be found.',
      408 => 'The request timed out. Please try again.',
      409 =>
        clean ?? 'This session changed elsewhere. Reload it and try again.',
      413 => 'That file is too large for this service.',
      422 =>
        clean ??
            'Some of the information was not accepted. Check it and try again.',
      429 =>
        'The AI service is busy right now. Please wait a moment and try again.',
      500 => 'The server ran into a problem. Please try again shortly.',
      502 =>
        'The AI service returned an unusable response. Your work is saved.',
      503 => 'The service is temporarily unavailable. Your work is saved.',
      504 => 'The AI service took too long. Please retry in a moment.',
      _ =>
        statusCode >= 500
            ? 'The service is temporarily unavailable. Please try again shortly.'
            : clean ?? 'The request could not be completed.',
    };
    return ApiException(
      message: message,
      statusCode: statusCode,
      detail: clean,
    );
  }

  factory ApiException.network({bool timeout = false}) => ApiException(
    message: timeout
        ? 'The request timed out. Check your connection and try again.'
        : 'You appear to be offline. Your work has been saved on this device.',
    isNetwork: true,
    isTimeout: timeout,
  );

  static String? _cleanDetail(String? value) {
    final text = value?.trim();
    if (text == null || text.isEmpty) return null;
    return text.length <= 300 ? text : '${text.substring(0, 300)}…';
  }

  @override
  String toString() => message;
}
