# Third-party notices

The root MIT license applies to original IndividualSource contributions.
It does not relicense dependencies, Apple software, or upstream patch context.

## AppleALC patch context

`SpeakerRouteLab/manual-selector.patch` contains context from
[AppleALC](https://github.com/acidanthera/AppleALC). Retain the following
upstream notice with that context and any applicable derivative distribution:

Copyright (c) 2016-2017, vit9696
All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice,
   this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.
3. Neither the name of the copyright holder nor the names of its contributors
   may be used to endorse or promote products derived from this software without
   specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED
AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

## External build dependencies

- [AppleALC](https://github.com/acidanthera/AppleALC): BSD-3-Clause.
- [Lilu](https://github.com/acidanthera/Lilu): BSD-3-Clause at the project level;
  bundled components have additional notices.
- [MacKernelSDK](https://github.com/acidanthera/MacKernelSDK): the pinned
  checkout includes APSL-2.0 and per-file notices. Consult the complete checkout.
- [OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) and
  [OpenCore Legacy Patcher](https://github.com/dortania/OpenCore-Legacy-Patcher):
  separate external projects; their sources, binaries and EFI configurations
  are not distributed here. Consult their respective licenses.

These dependencies are not vendored in the public source tree. Any future
binary release must review the licenses and notices of everything linked or
bundled; this file is not a license grant for third-party code.

## Apple platform

The app links against system frameworks supplied by macOS and is built using
Apple Command Line Tools. AppleHDA resources, kernel collections, extracted
disassembly, SDK headers and Apple binaries are not included. Obtain necessary
platform components under their applicable terms. Names of products and
projects identify compatibility only and do not imply endorsement.
