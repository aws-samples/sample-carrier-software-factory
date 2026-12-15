# Redmine seed for the Issue Radar EE e2e (design v0.1, T9). Run by setup.sh with
# `rails runner -e production` inside the Redmine container. Idempotent: it creates
# what is missing, fixes what differs, never deletes, and keeps existing API keys.
#
# Environment: EE_ADMIN_PW (the admin's password), EE_PROJECT (identifier),
# EE_REPOS and EE_LABELS (comma-separated possible values of the Repos and Labels
# fields). The last stdout line is `EE-JSON {"changes": [...], "secrets": {...}}`.
require 'json'
require 'securerandom'

out = { 'changes' => [], 'secrets' => {} }
change = ->(what) { out['changes'] << what }

if Redmine::DefaultData::Loader.no_data?
  Redmine::DefaultData::Loader.load('en')
  change.call('default data loaded (en)')
end

# The REST API on; nothing readable without signing in; nobody registers themselves.
{ 'rest_api_enabled' => '1', 'login_required' => '1', 'self_registration' => '0' }.each do |name, value|
  next if Setting.send(name).to_s == value
  Setting.send("#{name}=", value)
  change.call("setting #{name}=#{value}")
end

admin = User.find_by!(login: 'admin')
pw = ENV.fetch('EE_ADMIN_PW')
unless admin.check_password?(pw) && !admin.must_change_passwd?
  # The admin was still admin/admin (or someone changed it): a role account that
  # exists already could have been made in that window, so its key is not trusted.
  early = User.where(login: %w[ee-operator ee-automation ee-crew-alpha ee-triager ee-merger ee-reporter]).pluck(:login)
  raise "role users exist before the admin password was set (#{early.join(', ')}); delete them by hand and run again" unless early.empty?
  admin.password = pw
  admin.password_confirmation = pw
  admin.must_change_passwd = false
  admin.save!
  change.call('admin password set')
end
# Until the first run sets its password the admin is admin/admin; whatever was
# made with it in that window (tokens, other admins) is not kept.
admin_keys = Token.where(user_id: admin.id, action: %w[api feeds])
unless admin_keys.empty?
  admin_keys.delete_all
  change.call('admin API and feed keys revoked')
end

# key in secrets.yaml (redmine_<key>), login, project role, Redmine admin.
# ee-automation is a Redmine admin because the app reads /custom_fields.json and
# /users/<id>.json as automation, and Redmine serves both to admins only.
USERS = [
  ['operator',   'ee-operator',   'Operator',   'Manager',   false],
  ['automation', 'ee-automation', 'Automation', 'Manager',   true],
  ['crew_alpha', 'ee-crew-alpha', 'Crew Alpha', 'Developer', false],
  ['triager',    'ee-triager',    'Triager',    'Developer', false],
  ['merger',     'ee-merger',     'Merger',     'Developer', false],
  ['reporter',   'ee-reporter',   'Reporter',   'Reporter',  false],
].freeze

users = {}
USERS.each do |key, login, last, _role, is_admin|
  u = User.find_by(login: login)
  if u.nil?
    u = User.new(firstname: 'EE', lastname: last, mail: "#{login}@example.invalid")
    u.login = login
    u.admin = is_admin
    p = SecureRandom.urlsafe_base64(24) + 'aA1!' # nobody signs in as a role; not kept
    u.password = p
    u.password_confirmation = p
    u.mail_notification = 'none'
    u.status = User::STATUS_ACTIVE
    u.save!
    change.call("user #{login} created")
  end
  raise "user #{login} exists but is not active; unlock it by hand" unless u.active?
  if u.admin != is_admin
    u.admin = is_admin
    u.save!
    change.call("user #{login}: admin=#{is_admin}")
  end
  had_key = Token.where(user_id: u.id, action: 'api').exists?
  out['secrets']["redmine_#{key}"] = u.api_key
  change.call("API key issued for #{login}") unless had_key
  users[key] = u
end
extra = User.where(admin: true).where.not(login: ['admin', 'ee-automation']).pluck(:login)
raise "unexpected Redmine admins: #{extra.join(', ')}; check how they got there and remove them by hand" unless extra.empty?

ident = ENV.fetch('EE_PROJECT')
proj = Project.find_by(identifier: ident)
if proj.nil?
  proj = Project.new(name: 'EE multi-repo', identifier: ident, is_public: false)
  proj.enabled_module_names = ['issue_tracking']
  proj.trackers = Tracker.all
  proj.save!
  change.call("project #{ident} created")
end
unless (Tracker.all.to_a - proj.trackers.to_a).empty?
  proj.trackers = Tracker.all
  proj.save!
  change.call("project #{ident}: all trackers")
end
if proj.is_public
  proj.is_public = false
  proj.save!
  change.call("project #{ident}: private")
end

def list_field(name, values, change)
  cf = IssueCustomField.find_by(name: name)
  if cf.nil?
    cf = IssueCustomField.new(name: name, field_format: 'list')
    cf.multiple = true
    cf.is_for_all = true
    cf.visible = true
    cf.editable = true
    cf.possible_values = values
    cf.trackers = Tracker.all
    cf.save!
    change.call("custom field #{name} created")
    return
  end
  raise "custom field #{name} is not a multi-value list; fix it by hand" unless cf.field_format == 'list' && cf.multiple
  missing = values - cf.possible_values
  unless missing.empty?
    cf.possible_values = cf.possible_values + missing
    cf.save!
    change.call("custom field #{name}: added #{missing.join(', ')}")
  end
  unless cf.is_for_all && (Tracker.all.to_a - cf.trackers.to_a).empty?
    cf.is_for_all = true
    cf.trackers = Tracker.all
    cf.save!
    change.call("custom field #{name}: all projects and trackers")
  end
end

split = ->(v) { v.to_s.split(',').map(&:strip).reject(&:empty?).uniq }
list_field('Labels', split.call(ENV.fetch('EE_LABELS')), change)
list_field('Repos', split.call(ENV.fetch('EE_REPOS')), change)

USERS.each do |key, login, _last, role_name, _admin|
  role = Role.find_by!(name: role_name)
  m = Member.find_by(project_id: proj.id, user_id: users[key].id)
  if m.nil?
    m = Member.new(project_id: proj.id, user_id: users[key].id)
    m.role_ids = [role.id]
    m.save!
    change.call("#{ident}: #{login} added as #{role_name}")
  elsif m.role_ids.sort != [role.id]
    m.role_ids = [role.id]
    m.save!
    change.call("#{ident}: #{login} role -> #{role_name}")
  end
end

puts 'EE-JSON ' + out.to_json
