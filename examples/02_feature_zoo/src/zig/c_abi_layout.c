/* Generated C compiler reference by lagobind. */
#include "zoo.h"

size_t zooTestAbiLayout(size_t index) {
    static const size_t layout[] = {
        sizeof(ZPayload), _Alignof(ZPayload),
        sizeof(ZConfig), _Alignof(ZConfig),
        offsetof(ZConfig, mode),
        offsetof(ZConfig, flags),
        offsetof(ZConfig, gain),
        offsetof(ZConfig, enabled),
        offsetof(ZConfig, matrix),
        offsetof(ZConfig, payload),
    };
    return layout[index];
}
