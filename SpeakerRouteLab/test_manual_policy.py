import subprocess
import tempfile
import unittest
from pathlib import Path


class ManualPolicyTests(unittest.TestCase):
    def test_native_policy_with_fake_selector(self):
        source = Path(__file__).parent / "Sources"
        harness = r'''
#include "manual_policy.hpp"
#include <cassert>
#include <map>
#include <string>

struct Selector {
    std::map<int, std::string> options;
    int current = CS4208Manual::HeadphoneCode;
    int failAdd = -1;
    int failRemove = -1;
    unsigned mutations = 0;
    bool valueExists(int value) { return options.count(value) != 0; }
    int replaceAvailableSelection(int, const char *) = delete;
    int addAvailableSelection(int value, const char *name) {
        mutations++;
        if (value == failAdd) return 8;
        assert(!valueExists(value));
        options[value] = name;
        return 0;
    }
    int removeAvailableSelection(int value) {
        mutations++;
        if (value == failRemove) return 9;
        options.erase(value);
        return 0;
    }
};

int main() {
    const int speaker = CS4208Manual::SpeakerCode;
    const int headphone = CS4208Manual::HeadphoneCode;
    const int values[] = {speaker, headphone};
    const char *const names[] = {"Internal Speakers", "Headphones"};
    int rollback = 0;

    assert(CS4208Manual::isManualPath(speaker, 18));
    assert(CS4208Manual::isManualPath(headphone, 16));
    assert(!CS4208Manual::isManualPath(speaker, 16));
    assert(!CS4208Manual::isManualPath(headphone, 18));
    assert(!CS4208Manual::isManualPath(0, 18));
    assert(!CS4208Manual::isManualPath(headphone, 34));

    Selector s;
    s.options[headphone] = "Old headphone label";
    assert(CS4208Manual::ensureSelections(s, values, names, 0, rollback) == 0);
    assert(s.options.size() == 2 && s.current == headphone);
    assert(s.options[speaker] == "Internal Speakers");
    assert(s.options[headphone] == "Old headphone label");
    s.options[speaker] = "Native speaker label";
    const unsigned before = s.mutations;
    for (unsigned i = 0; i < 50; i++)
        assert(CS4208Manual::ensureSelections(s, values, names, 0, rollback) == 0);
    assert(s.mutations == before);
    assert(s.options[speaker] == "Native speaker label");
    assert(s.options[headphone] == "Old headphone label");

    // Repeated native refreshes may remove one source; republish without selecting.
    for (unsigned i = 0; i < 50; i++) {
        s.current = i % 2 ? speaker : headphone;
        s.options.erase(i % 2 ? headphone : speaker);
        const int chosen = s.current;
        assert(CS4208Manual::ensureSelections(s, values, names, 0, rollback) == 0);
        assert(s.options.size() == 2 && s.current == chosen);
    }

    Selector addFailure;
    addFailure.failAdd = headphone;
    assert(CS4208Manual::ensureSelections(addFailure, values, names, 0, rollback) == 8);
    assert(addFailure.options.empty() && rollback == 0);

    Selector existingHeadphone;
    existingHeadphone.options[headphone] = "Preserved original";
    assert(CS4208Manual::ensureSelections(existingHeadphone, values, names, 0, rollback) == 0);
    assert(existingHeadphone.options.size() == 2 && existingHeadphone.mutations == 1);
    assert(existingHeadphone.options[headphone] == "Preserved original");

    Selector firstFailure;
    firstFailure.options[headphone] = "Preserved headphone";
    firstFailure.failAdd = speaker;
    assert(CS4208Manual::ensureSelections(firstFailure, values, names, 0, rollback) == 8);
    assert(firstFailure.options.size() == 1 && rollback == 0);
    assert(firstFailure.options[headphone] == "Preserved headphone");

    Selector secondFailure;
    secondFailure.options[speaker] = "Preserved speaker";
    secondFailure.failAdd = headphone;
    assert(CS4208Manual::ensureSelections(secondFailure, values, names, 0, rollback) == 8);
    assert(secondFailure.options.size() == 1 && rollback == 0);
    assert(secondFailure.options[speaker] == "Preserved speaker");

    Selector empty;
    assert(CS4208Manual::ensureSelections(empty, values, names, 0, rollback) == 0);
    assert(empty.options.size() == 2);

    Selector rollbackFailure;
    rollbackFailure.failAdd = headphone;
    rollbackFailure.failRemove = speaker;
    assert(CS4208Manual::ensureSelections(rollbackFailure, values, names, 0, rollback) == 8);
    assert(rollback == 9);
}
'''
        with tempfile.TemporaryDirectory(prefix="cs4208-policy-test-") as directory:
            path = Path(directory)
            (path / "policy.cpp").write_text(harness)
            subprocess.run(
                ["xcrun", "clang++", "-std=c++14", "-Wall", "-Wextra", "-Werror",
                 "-I", str(source), str(path / "policy.cpp"), "-o", str(path / "policy")],
                check=True,
            )
            subprocess.run([str(path / "policy")], check=True)


if __name__ == "__main__":
    unittest.main()
