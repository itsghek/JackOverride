#ifndef CS4208_MANUAL_POLICY_HPP
#define CS4208_MANUAL_POLICY_HPP

namespace CS4208Manual {
constexpr unsigned SpeakerCode = 0x6973706b;
constexpr unsigned HeadphoneCode = 0x6864706e;

inline bool isManualPath(unsigned code, unsigned node) {
    return (code == SpeakerCode && node == 18) ||
           (code == HeadphoneCode && node == 16);
}

template <typename Selector, typename Status>
Status ensureSelections(Selector &selector, const int (&values)[2],
                        const char *const (&names)[2], Status success,
                        Status &rollbackError) {
    bool added[2] = {false, false};
    rollbackError = success;
    for (unsigned i = 0; i < 2; i++) {
        if (selector.valueExists(values[i]))
            continue;
        // Sonoma's replace API substitutes the array entry, not its description.
        Status status = selector.addAvailableSelection(values[i], names[i]);
        if (status != success) {
            for (unsigned j = 0; j < i; j++) {
                if (!added[j]) continue;
                Status rollback = selector.removeAvailableSelection(values[j]);
                if (rollback != success) rollbackError = rollback;
            }
            return status;
        }
        added[i] = true;
    }
    return success;
}
}

#endif
