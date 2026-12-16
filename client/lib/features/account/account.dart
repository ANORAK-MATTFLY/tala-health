/// What a person may do (backend/src/tala/accounts/models.py).
enum Role {
  doctor('Médecin', 'Analyse les images.'),
  administrator('Administrateur', 'Analyse les images, gère les comptes et voit le journal.');

  const Role(this.label, this.description);

  final String label, description;

  static Role parse(String name) => values.firstWhere((r) => r.name == name, orElse: () => doctor);
}

/// The person who is signed in.
class Account {
  const Account(this.name, this.role, {this.warning});

  Account.fromJson(Map<String, dynamic> json)
      : this(json['name'] as String, Role.parse(json['role'] as String), warning: json['warning'] as String?);

  /// Said at login: something to fix, which does not stop the work.
  final String? warning;

  final String name;
  final Role role;

  bool get isAdministrator => role == Role.administrator;
}

/// An account as an administrator sees it.
class ManagedAccount extends Account {
  ManagedAccount.fromJson(super.json)
      : id = json['id'] as int,
        active = json['active'] as bool,
        locked = json['locked'] as bool,
        super.fromJson();

  final int id;
  final bool active;

  /// After too many wrong PINs; a new PIN unlocks it.
  final bool locked;
}

/// A line of the access log.
class LogEntry {
  LogEntry.fromJson(Map<String, dynamic> json)
      : at = DateTime.parse(json['at'] as String).toLocal(),
        action = json['action'] as String,
        who = json['who'] as String,
        about = json['about'] as String,
        computer = json['computer'] as String;

  final DateTime at;
  final String action, who, about, computer;
}
