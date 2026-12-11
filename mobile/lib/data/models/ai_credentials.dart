class OpenRouterKeyStatus {
  const OpenRouterKeyStatus({
    required this.configured,
    required this.serverFallbackAvailable,
    this.maskedKey,
  });

  final bool configured;
  final bool serverFallbackAvailable;
  final String? maskedKey;

  factory OpenRouterKeyStatus.fromJson(Map<String, dynamic> json) =>
      OpenRouterKeyStatus(
        configured: json['configured'] == true,
        serverFallbackAvailable: json['server_fallback_available'] == true,
        maskedKey: json['masked_key'] is String
            ? json['masked_key'] as String
            : null,
      );
}
