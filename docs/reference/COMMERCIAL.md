# Commercial distribution: release and licensing gates

**Do not interpret “commercial project” as automatic permission to redistribute all dependencies under a proprietary license.** This repository is source code plus deployment recipes; it is not a licensed installer, legal opinion, product certification or warranty. Select the original project's distribution license and ownership terms with your organization before distribution. No third-party package or model license is replaced by this source delivery.

## Components needing explicit review

- **PyQt6 / Qt:** PyQt6 is generally offered under GPL terms or a commercial license. A closed-source product may require an appropriate commercial PyQt license; Qt itself and bundled modules/plugins have separate applicable terms. Verify your exact distribution with the vendors. PySide6 can have different licensing options but is not the requested toolkit and has not been substituted here. Commercial use and proprietary redistribution are not the same legal question.
- **Ultralytics / model weights:** the optional AI integration can bring AGPL or commercial licensing requirements. Check both inference software and each model's terms. Weights are not included. Do not treat a downloaded model as license-free merely because it is publicly available.
- **FFmpeg / codecs:** obligations depend on the exact FFmpeg build and linked codecs. `libx264` can change GPL obligations for a distributed build, and codec patents may be relevant in some markets. The recording pipeline explicitly requests this encoder. Review codecs, external-binary distribution and notices before shipping an installer/device image.
- **OpenCV, cryptography, ONVIF client, Python and transitive dependencies:** inventory exact versions, licenses, bundled native libraries, required attribution/notices and modifications. A pip dependency list is not a full native-library SBOM.
- **Product name:** “Sentinel” is a working title, not a cleared trademark. Perform your own naming/trademark review.

## Before selling or relying on this product

1. Complete the hardware matrix: every camera/firmware/auth mode, USB driver, OS/CPU and approved model.
2. Replace the prototype recorder with an independent, supervised stream-copy recording pipeline if continuous/full-resolution/evidentiary footage is promised.
3. Perform multi-day soak tests, power/network outage recovery, disk-full tests, restore drills and real PTZ timeout/stop tests.
4. Define service levels, maximum supported cameras/viewers, hardware sizing, retention/privacy policy, prohibited use and support boundaries.
5. Add versioned migrations, secure installers, signing, update/rollback system, SBOM generation, vulnerability monitoring and support/security contact.
6. Review security architecture independently, patch/retest findings and validate secure defaults on all target platforms.
7. Obtain legal advice on local surveillance, consent, workplace monitoring, data protection and cross-border access. For a Ugandan deployment, include applicable Ugandan privacy/data-protection obligations in that review rather than assuming a home-network origin exempts all use.
8. Decide which missing enterprise features are required for your market: granular access, MFA/SSO, notification delivery, per-camera retention, search/calendar timeline, legal hold, original quality/audio, failover and audit integrity.

The supplied documentation is an engineering handover, not evidence that these gates are complete.
