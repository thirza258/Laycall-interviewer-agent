class AuthUser {
  const AuthUser({
    required this.id,
    required this.email,
    required this.displayName,
    required this.emailVerified,
    required this.isAdmin,
    this.headline,
    this.targetRole,
  });

  final String id;
  final String email;
  final String displayName;
  final bool emailVerified;
  final bool isAdmin;
  final String? headline;
  final String? targetRole;

  factory AuthUser.fromJson(Map<String, dynamic> json) {
    final profile = (json['profile'] as Map?)?.cast<String, dynamic>();
    return AuthUser(
      id: json['id'] as String? ?? '',
      email: json['email'] as String? ?? '',
      displayName: json['display_name'] as String? ?? 'Candidate',
      emailVerified: json['email_verified'] == true,
      isAdmin: json['is_admin'] == true,
      headline: profile?['headline'] as String?,
      targetRole: profile?['target_role'] as String?,
    );
  }
}

class AuthSession {
  const AuthSession({
    required this.accessToken,
    required this.refreshToken,
    required this.user,
  });

  final String accessToken;
  final String? refreshToken;
  final AuthUser user;

  factory AuthSession.fromJson(Map<String, dynamic> json) => AuthSession(
    accessToken: json['access_token'] as String? ?? '',
    refreshToken: json['refresh_token'] as String?,
    user: AuthUser.fromJson(
      (json['user'] as Map?)?.cast<String, dynamic>() ?? const {},
    ),
  );
}
