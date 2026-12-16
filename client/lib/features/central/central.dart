/// The hospital's connection to TALA Central, the TALA team's server (backend/src/tala/central/service.py, `state`).
class CentralState {
  CentralState.fromJson(Map<String, dynamic> json)
      : connected = json['connected'] as bool,
        address = json['address'] as String,
        hospital = json['hospital'] as String,
        licence = json['licence'] == null ? null : Licence.fromJson(json['licence'] as Map<String, dynamic>),
        imagesAllowed = json['images_allowed'] as bool,
        imagesAccepted = json['images_accepted'] as bool,
        newVersion = (json['release'] as Map?)?['version'] as String?,
        newVersionNotes = (json['release'] as Map?)?['notes'] as String? ?? '',
        lastSync = json['last_sync'] == null ? null : DateTime.parse(json['last_sync'] as String).toLocal(),
        problem = json['problem'] as String,
        waiting = json['waiting'] as int,
        version = json['version'] as String;

  final bool connected;
  final String address, hospital, problem, version, newVersionNotes;
  final Licence? licence;

  /// By the TALA team, after an agreement with the hospital; then by an administrator of the hospital.
  final bool imagesAllowed, imagesAccepted;

  /// A version newer than this one; null when there is none.
  final String? newVersion;
  final DateTime? lastSync;

  /// What is not sent yet.
  final int waiting;

  bool get canShareImages => connected && imagesAllowed && imagesAccepted;
}

class Licence {
  Licence.fromJson(Map<String, dynamic> json)
      : plan = json['plan'] as String,
        expires = DateTime.parse(json['expires'] as String),
        expired = json['state'] == 'expired',
        ending = json['state'] == 'ending';

  final String plan;
  final DateTime expires;
  final bool expired, ending;

  /// What to say to everyone, when there is something to say. It never stops the work.
  String? get warning => expired
      ? "La licence de TALA Health a expiré le ${shortDate(expires)}. Vous pouvez continuer à travailler : prévenez votre administrateur."
      : ending
          ? 'La licence de TALA Health se termine le ${shortDate(expires)} : prévenez votre administrateur.'
          : null;
}

/// What the doctor concluded about a breast, and from what.
class Opinion {
  const Opinion({required this.agrees, required this.conclusion, required this.basis});

  final bool agrees;
  final Conclusion conclusion;
  final Basis basis;

  Map<String, Object> toJson() => {'agrees': agrees, 'conclusion': conclusion.id, 'basis': basis.name};
}

enum Conclusion {
  unknown('unknown', 'Pas encore connu'),
  cancer('cancer', 'Cancer'),
  noCancer('no_cancer', 'Pas de cancer');

  const Conclusion(this.id, this.label);

  final String id, label;
}

enum Basis {
  biopsy('Biopsie'),
  radiologist('Avis du radiologue'),
  none('');

  const Basis(this.label);

  final String label;
}

String shortDate(DateTime d) => '${'${d.day}'.padLeft(2, '0')}/${'${d.month}'.padLeft(2, '0')}/${d.year}';
