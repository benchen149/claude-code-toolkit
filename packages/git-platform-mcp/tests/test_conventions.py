import pytest

from git_platform_mcp.conventions import (
    PROTECTED_BRANCHES,
    assert_deletable,
    feature_branch_name,
    is_feature_branch,
    validate_issue_title,
)
from git_platform_mcp.errors import GitPlatformError


@pytest.mark.parametrize("title", ["feat: add xxx", "fix(api): handle empty"])
def test_valid_issue_titles_pass(title):
    assert validate_issue_title(title) == title


@pytest.mark.parametrize(
    "title", ["add xxx", "feat:add", "feat: 新增功能", "foo: bar", ""]
)
def test_invalid_issue_titles_raise(title):
    with pytest.raises(GitPlatformError):
        validate_issue_title(title)


def test_feature_branch_name():
    assert feature_branch_name(34, "add-git-platform-mcp") == "34-add-git-platform-mcp"


@pytest.mark.parametrize("slug", ["Add Thing", "a_b", "", "-x"])
def test_bad_slug_raises(slug):
    with pytest.raises(GitPlatformError):
        feature_branch_name(34, slug)


def test_non_positive_issue_raises():
    with pytest.raises(GitPlatformError):
        feature_branch_name(0, "x")


def test_is_feature_branch():
    assert is_feature_branch("34-add-x")
    for name in ["develop", "main", "feature/x", "34", "34-"]:
        assert not is_feature_branch(name)


def test_assert_deletable():
    assert PROTECTED_BRANCHES == {"main", "develop"}
    for name in ["main", "develop"]:
        with pytest.raises(GitPlatformError):
            assert_deletable(name)
    assert_deletable("34-add-x")
