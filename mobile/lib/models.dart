// Sunucudan gelen verilerin uygulamada kullanılan kısımları.

String _s(dynamic v) => v == null ? '' : '$v';
List<String> _list(dynamic v) => v is List ? [for (final e in v) '$e'] : const [];
int? _int(dynamic v) => v is num ? v.round() : null;

class User {
  User({required this.id, required this.email, required this.displayName, required this.role});
  final String id;
  final String email;
  final String displayName;
  final String role;

  String get initial => (displayName.isNotEmpty ? displayName : email).characters1.toUpperCase();

  factory User.fromJson(dynamic j) => User(
        id: _s(j['id']),
        email: _s(j['email']),
        displayName: _s(j['display_name']),
        role: _s(j['role']),
      );
}

extension on String {
  String get characters1 => isEmpty ? '?' : String.fromCharCode(runes.first);
}

class OAuthProvider {
  OAuthProvider(this.id, this.name);
  final String id;
  final String name;
}

class AuthStatus {
  AuthStatus({required this.registrationOpen, required this.providers});
  final bool registrationOpen;
  final List<OAuthProvider> providers;

  factory AuthStatus.fromJson(dynamic j) => AuthStatus(
        registrationOpen: j['registration_open'] == true,
        providers: [
          for (final p in (j['oauth_providers'] as List? ?? const [])) OAuthProvider(_s(p['id']), _s(p['name'])),
        ],
      );
}

class Job {
  Job({
    required this.id,
    required this.title,
    required this.company,
    required this.location,
    required this.source,
    required this.description,
    required this.applyUrl,
    required this.score,
    required this.matched,
    required this.gaps,
    required this.fitSummary,
    required this.pick,
    required this.createdAt,
    this.expiry = 'active',
    this.expiryNote = '',
    this.titleTr = '',
    this.descriptionTr = '',
  });

  final String id;
  final String title;
  final String company;
  final String location;
  final String source;
  final String description;
  final String applyUrl;
  final int? score;
  final List<String> matched;
  final List<String> gaps;
  final String fitSummary;
  final String pick; // '' | 'picked' | 'passed'
  final String createdAt;
  /// 'active' | 'expired' (son başvuru tarihi geçti) | 'stale' (uzun süredir kaynakta görünmüyor)
  final String expiry;
  final String expiryNote;
  /// "Türkçeye çevir" ile saklanan çeviri (boşsa çevrilmedi).
  final String titleTr;
  final String descriptionTr;

  factory Job.fromJson(Map<String, dynamic> j) {
    final analysis = j['analysis'] is Map ? j['analysis'] as Map : const {};
    final apply = j['apply'] is Map ? j['apply'] as Map : const {};
    return Job(
      id: _s(j['id']),
      title: _s(j['title']),
      company: _s(j['company']),
      location: _s(j['location']),
      source: _s(j['source']),
      description: _s(j['description']),
      applyUrl: _s(apply['apply_url']).isNotEmpty ? _s(apply['apply_url']) : _s(j['apply_url']),
      score: _int(analysis['match_score']),
      matched: _list(analysis['matched_skills']),
      gaps: _list(analysis['gap_skills']),
      fitSummary: _s(analysis['fit_summary']),
      pick: _s(j['pick']),
      createdAt: _s(j['created_at']),
      expiry: _s(j['expiry']).isEmpty ? 'active' : _s(j['expiry']),
      expiryNote: _s(j['expiry_note']),
      titleTr: _s(j['title_tr']),
      descriptionTr: _s(j['description_tr']),
    );
  }

  Job copyWith({String? pick, String? titleTr, String? descriptionTr}) => Job(
        id: id,
        title: title,
        company: company,
        location: location,
        source: source,
        description: description,
        applyUrl: applyUrl,
        score: score,
        matched: matched,
        gaps: gaps,
        fitSummary: fitSummary,
        pick: pick ?? this.pick,
        createdAt: createdAt,
        expiry: expiry,
        expiryNote: expiryNote,
        titleTr: titleTr ?? this.titleTr,
        descriptionTr: descriptionTr ?? this.descriptionTr,
      );
}

class Tailored {
  Tailored({required this.cvText, required this.coverLetter, required this.provider, required this.model});
  final String cvText;
  final String coverLetter;
  final String provider;
  final String model;

  bool get byModel => provider != 'local' && provider.isNotEmpty;

  factory Tailored.fromJson(Map<String, dynamic> j) => Tailored(
        cvText: _s(j['tailored_cv_text']),
        coverLetter: _s(j['cover_letter']),
        provider: _s(j['provider']),
        model: _s(j['model']),
      );
}

class JobDetail {
  JobDetail({required this.job, required this.application});
  final Job job;
  final Tailored? application;

  factory JobDetail.fromJson(Map<String, dynamic> j) => JobDetail(
        job: Job.fromJson(Map<String, dynamic>.from(j['job'] as Map)),
        application: j['application'] is Map ? Tailored.fromJson(Map<String, dynamic>.from(j['application'])) : null,
      );
}

class GeneratedCv {
  GeneratedCv({
    required this.id,
    required this.company,
    required this.jobTitle,
    required this.status,
    required this.language,
    required this.updatedAt,
    required this.error,
  });
  final String id;
  final String company;
  final String jobTitle;
  final String status;
  final String language;
  final String updatedAt;
  final String error;

  factory GeneratedCv.fromJson(Map<String, dynamic> j) => GeneratedCv(
        id: _s(j['id']),
        company: _s(j['company']),
        jobTitle: _s(j['job_title']),
        status: _s(j['status']),
        language: _s(j['language']),
        updatedAt: _s(j['updated_at']),
        error: _s(j['error']),
      );
}

class AppNotification {
  AppNotification({required this.level, required this.title, required this.message, required this.read});
  final String level;
  final String title;
  final String message;
  final bool read;
}

class Notifications {
  Notifications({required this.unread, required this.items});
  final int unread;
  final List<AppNotification> items;

  factory Notifications.fromJson(Map<String, dynamic> j) => Notifications(
        unread: _int(j['unread']) ?? 0,
        items: [
          for (final n in (j['items'] as List? ?? const []))
            AppNotification(
              level: _s(n['level']),
              title: _s(n['title']),
              message: _s(n['message']),
              read: _s(n['read_at']).isNotEmpty,
            ),
        ],
      );
}
