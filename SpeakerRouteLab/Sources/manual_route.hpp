#ifndef CS4208_MANUAL_ROUTE_HPP
#define CS4208_MANUAL_ROUTE_HPP

#include <Headers/kern_patcher.hpp>

void cs4208PrepareManualSelector(KernelPatcher &patcher, size_t index,
                                mach_vm_address_t address, size_t size);

#endif
