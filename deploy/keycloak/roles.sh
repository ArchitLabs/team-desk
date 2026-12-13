#!/bin/bash
# Team Desk's roles in a realm that already exists. Keycloak reads keycloak/team-desk-realm.json only when it
# creates the realm, so a running server gets the roles from this script instead. Run it on the server, in Team
# Desk's folder; it runs itself inside the Keycloak container, as Keycloak's admin (kcadm.sh, with the admin password
# the container already has), and changes only the realm team-desk:
#
#   deploy/keycloak/roles.sh setup                 the realm roles developer and viewer; the client scope
#                                                  team-desk-roles, which puts the user's roles in the access token
#                                                  as `roles`; that scope for every client made from now on, and added
#                                                  to every client the realm has already made (Claude Code's included)
#   deploy/keycloak/roles.sh grant <user> <role>   give a user a role (a client's service account is the user
#                                                  service-account-<client id>)
#   deploy/keycloak/roles.sh add-user <user> <role>
#                                                  a new user with that role. The password is read from standard
#                                                  input, never an argument, for example from your keychain:
#                                                  security find-generic-password -s <item> -w | ssh <server> \
#                                                    'cd team-desk && deploy/keycloak/roles.sh add-user <user> <role>'
#   deploy/keycloak/roles.sh list                  every user, and their Team Desk roles
#
# A token carries the roles from the next sign-in or refresh on; a token issued before has none, and Team Desk
# refuses it everything until then. Prints no password and no token.
set -euo pipefail
KC=${KCADM:-/opt/keycloak/bin/kcadm.sh}
if [[ ! -x $KC ]]; then   # on the server, not in the container: run this same script in there (stdin goes along)
  exec docker compose exec -T keycloak bash -c "$(cat "${BASH_SOURCE[0]}")" roles.sh "$@"
fi
REALM=team-desk
SERVER=${KC_SERVER:-http://127.0.0.1:8080}
CONFIG=$(mktemp)
trap 'rm -f "$CONFIG"' EXIT
kc() { "$KC" "$@" --config "$CONFIG"; }
die() { echo "roles.sh: $*" >&2; exit 1; }

kc config credentials --server "$SERVER" --realm master \
  --user "${KC_BOOTSTRAP_ADMIN_USERNAME:-admin}" --password "${KC_BOOTSTRAP_ADMIN_PASSWORD:?no admin password}" \
  >/dev/null 2>&1 || die "cannot sign in to Keycloak as its admin"

role_ok() { [[ $1 == developer || $1 == viewer ]] || die "no Team Desk role $1 (developer or viewer)"; }
# bash only from here: the Keycloak image has no grep, sed or python
user_id() {
  local id
  read -r id < <(kc get users -r $REALM -q "username=$1" -q exact=true --fields id --format csv --noquotes) || true
  echo "${id:-}"
}
scope_id() {
  local id name
  while IFS=, read -r id name; do [[ $name == "$1" ]] && echo "$id"; done \
    < <(kc get client-scopes -r $REALM --fields id,name --format csv --noquotes)
  return 0
}

has_scope() {   # has_scope <path of a list of client scopes>: team-desk-roles is in it
  local name
  while read -r name; do [[ $name == team-desk-roles ]] && return 0; done \
    < <(kc get "$1" -r $REALM --fields name --format csv --noquotes)
  return 1
}

setup() {
  for r in developer viewer; do
    kc get roles/$r -r $REALM >/dev/null 2>&1 || kc create roles -r $REALM -s name=$r \
      -s "description=Team Desk: $([[ $r == viewer ]] && echo 'reads tickets and runbooks' || echo 'reads, files tickets and comments')"
  done
  local sid mapper
  sid=$(scope_id team-desk-roles)
  if [[ -z $sid ]]; then
    kc create client-scopes -r $REALM -s name=team-desk-roles -s protocol=openid-connect \
      -s "description=The user's Team Desk roles, in the access token as roles" \
      -s 'attributes."include.in.token.scope"=false' -s 'attributes."display.on.consent.screen"=false'
    sid=$(scope_id team-desk-roles)
  fi
  read -r mapper < <(kc get client-scopes/$sid/protocol-mappers/models -r $REALM --fields name --format csv \
                     --noquotes) || true
  if [[ ${mapper:-} != roles ]]; then
    kc create client-scopes/$sid/protocol-mappers/models -r $REALM -s name=roles -s protocol=openid-connect \
      -s protocolMapper=oidc-usermodel-realm-role-mapper -s 'config."claim.name"=roles' \
      -s 'config.multivalued=true' -s 'config."jsonType.label"=String' -s 'config."access.token.claim"=true' \
      -s 'config."id.token.claim"=false' -s 'config."userinfo.token.claim"=false' \
      -s 'config."introspection.token.claim"=true'
  fi
  # the scope may carry these two roles even into a client whose full scope is off (adding one twice is a no-op)
  kc create client-scopes/$sid/scope-mappings/realm -r $REALM >/dev/null \
    -b "[$(kc get roles/developer -r $REALM), $(kc get roles/viewer -r $REALM)]"
  has_scope realms/$REALM/default-default-client-scopes \
    || kc update realms/$REALM/default-default-client-scopes/$sid -r $REALM >/dev/null
  local id cid
  while IFS=, read -r id cid; do
    case $cid in account|account-console|admin-cli|broker|realm-management|security-admin-console) continue ;; esac
    has_scope clients/$id/default-client-scopes && continue
    kc update clients/$id/default-client-scopes/$sid -r $REALM >/dev/null
    echo "team-desk-roles added to $cid"
  done < <(kc get clients -r $REALM --fields id,clientId --format csv --noquotes)
  echo "setup done: roles developer and viewer, scope team-desk-roles (claim roles)"
}

grant() {
  local user=${1:?usage: grant <user> <role>} role=${2:?usage: grant <user> <role>}
  role_ok "$role"
  [[ -n $(user_id "$user") ]] || die "no user $user"
  kc add-roles -r $REALM --uusername "$user" --rolename "$role"
  echo "$user has $role"
}

add_user() {
  local user=${1:?usage: add-user <user> <role>} role=${2:?usage: add-user <user> <role>} pw
  role_ok "$role"
  [[ -z $(user_id "$user") ]] || die "a user $user exists already (use grant)"
  IFS= read -r pw || true
  (( ${#pw} >= 12 )) || die "no password on standard input (12 characters at least)"
  pw=${pw//\\/\\\\}; pw=${pw//\"/\\\"}
  # the user and the password as one JSON body on standard input (printf is bash's own): never an argument
  printf '{"username":"%s","enabled":true,"emailVerified":true,"firstName":"Demo","lastName":"%s","email":"%s@example.com","credentials":[{"type":"password","value":"%s","temporary":false}]}' \
    "$user" "$role" "$user" "$pw" | kc create users -r $REALM -f - >/dev/null
  pw=
  grant "$user" "$role"
}

list() {
  local id user roles r
  while IFS=, read -r id user; do
    roles=
    while read -r r; do
      [[ $r == developer || $r == viewer ]] && roles+="${roles:+, }$r"
    done < <(kc get users/$id/role-mappings/realm -r $REALM --fields name --format csv --noquotes)
    echo "$user: ${roles:-no Team Desk role}"
  done < <(kc get users -r $REALM --fields id,username --format csv --noquotes)
}

case ${1:-} in
  setup) setup ;;
  grant) grant "${2:-}" "${3:-}" ;;
  add-user) add_user "${2:-}" "${3:-}" ;;
  list) list ;;
  *) die "usage: roles.sh setup | grant <user> <role> | add-user <user> <role> | list" ;;
esac
