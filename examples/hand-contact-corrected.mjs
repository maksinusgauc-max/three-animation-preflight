import broken from './hand-contact.mjs';
import { suggestSurfaceContact } from '../src/index.mjs';
const {probe,surface,radius,contactMax}=broken.surfaceContacts[0];
export default {
 ...broken,
 sample(time,frame) {
   broken.sample(time,frame);
   // This demo probe is under an identity scene transform. On an actual rig,
   // convert the world target into the controller's space and solve the arm IK.
   const correction=suggestSurfaceContact(surface,probe.getWorldPosition(probe.position.clone()),
     {radius,contactMax,targetGap:.002,maxCorrection:.05});
   if (correction.reached) probe.position.add(correction.offset);
 },
};
