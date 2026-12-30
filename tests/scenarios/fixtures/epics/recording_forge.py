"""A recording issue store for one repository, in place of an external forge, and the patches
that point the installed app at it."""

from fr import _hosts, hostclient
from fr.ghclient import PublicationProject
from fr.issue_relations import ChildState, IssueState, QualifiedIssue


class RecordingForge:
    def __init__(self, repo):
        self.repo = repo
        self.issues = {}
        self.parents = {}
        self.events = []

    def install(self):
        """Serve the installed app from this store; only the remote's web identity is
        simulated."""
        hostclient.client_for = lambda root: self
        _hosts.origin_slug = lambda root: self.repo
        _hosts.origin_hostname = lambda root: "github.com"
        return self

    def seed(self, *numbers):
        """Open issues that exist before the scenario starts."""
        for number in numbers:
            self.issues[number] = self._issue(number, f"Issue {number}", "")

    def _issue(self, number, title, body):
        url = f"https://github.com/{self.repo}/issues/{number}"
        return dict(
            number=number,
            title=title,
            body=body,
            author={"login": "operator"},
            state="OPEN",
            url=url,
        )

    def authenticated_login(self):
        return "operator"

    def publication_project(self, repo):
        assert repo == self.repo
        return PublicationProject(f"https://github.com/{repo}", True, True, "main")

    def repo_permission(self, repo, login):
        assert repo == self.repo and login == "operator"
        return "write"

    def ref_kind(self, repo, number):
        assert repo == self.repo and number in self.issues
        return "issue"

    def scan_issue_bodies(self, repo, *, limit):
        assert repo == self.repo and len(self.issues) < limit
        self.events.append(("scan", repo))
        return list(self.issues.values())

    def view_issue_record(self, repo, number):
        assert repo == self.repo
        self.events.append(("view", number))
        return self.issues[number].copy()

    def issue_association(self, repo, number):
        assert repo == self.repo and number in self.issues
        return "NONE"

    def list_sub_issues(self, repo, number):
        self.events.append(("children", number))
        return tuple(
            ChildState(child, IssueState(self.issues[child.number]["state"].lower()))
            for child, parent in self.parents.items()
            if parent == QualifiedIssue(repo, number)
        )

    def parent_issue(self, repo, number):
        self.events.append(("parent", number))
        return self.parents.get(QualifiedIssue(repo, number))

    def attach_sub_issue(self, parent, child):
        assert child not in self.parents
        self.events.append(("attach", child.number))
        self.parents[child] = parent

    def create_issue(self, repo, *, title, body, labels):
        assert repo == self.repo and not labels
        number = max(self.issues, default=0) + 1
        self.events.append(("create", number))
        self.issues[number] = self._issue(number, title, body)
        return self.issues[number]["url"]

    def edit_issue_body(self, repo, number, body):
        assert repo == self.repo
        self.events.append(("edit", number))
        self.issues[number]["body"] = body

    def edit_issue_state(self, repo, number, *, state, reason):
        assert repo == self.repo and state == "CLOSED"
        self.events.append(("close", number))
        self.issues[number]["state"] = state

    def writes(self):
        return [event for event in self.events if event[0] in {"create", "attach", "edit", "close"}]
