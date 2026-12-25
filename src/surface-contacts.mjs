import { Triangle, Vector3 } from 'three';

const SIDE_EPS = 1e-7;
const finitePoint = p => p?.isVector3 && [p.x,p.y,p.z].every(Number.isFinite);
function nonnegative(value, name) {
  if (!Number.isFinite(value) || value < 0) throw new TypeError(name+' must be finite and non-negative');
}
function band({radius=0,contactMin=0,contactMax=.01}={}) {
  nonnegative(radius,'radius'); nonnegative(contactMin,'contactMin'); nonnegative(contactMax,'contactMax');
  if (contactMax < contactMin) throw new TypeError('contactMax must be at least contactMin');
  return {radius,contactMin,contactMax};
}
export function checkSurface(surface) {
  if (!surface?.isMesh || surface.isInstancedMesh || surface.isBatchedMesh ||
      typeof surface.getVertexPosition !== 'function') throw new TypeError('surface must be a single supported triangle mesh');
  return surface;
}

function refreshObjectTree(object) {
  while (object.parent) object=object.parent;
  object.updateMatrixWorld(true);
}
function snapshot(surface) {
  checkSurface(surface);
  refreshObjectTree(surface);
  if (surface.isSkinnedMesh && surface.skeleton) {
    // Detached skeletons may live outside the object's tree.
    for (const bone of surface.skeleton.bones) bone?.updateWorldMatrix(true,false);
    surface.skeleton.update();
  }
  const {geometry:g,matrixWorld:matrix}=surface;
  const sign=Math.sign(matrix.determinant());
  if (!sign || !matrix.elements.every(Number.isFinite)) throw new TypeError('Surface has an invalid world transform');
  const position=g?.getAttribute('position'),index=g?.index;
  if (position?.itemSize!==3 || position.count<3) throw new TypeError('Surface has no triangle positions');
  const total=index?.count??position.count;
  const start=Math.max(0,g.drawRange.start);
  const end=Math.min(total,start+g.drawRange.count);
  if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start%3 || end%3 || end-start<3) {
    throw new TypeError('Surface draw range must contain complete triangles');
  }
  const world=[],faces=[];
  const vertex=i=>{
    if (!Number.isSafeInteger(i)||i<0||i>=position.count) throw new TypeError('Surface has an invalid triangle index');
    if (!world[i]) {
      const p=surface.getVertexPosition(i,new Vector3()).applyMatrix4(matrix);
      if (!finitePoint(p)) throw new TypeError('Surface has a non-finite position');
      world[i]=p;
    }
    return world[i];
  };
  for(let i=start;i<end;i+=3) {
    const v=k=>vertex(index?index.getX(i+k):i+k);
    const tri=new Triangle(v(0),v(1),v(2));
    const normal=tri.getNormal(new Vector3()).multiplyScalar(sign);
    if (normal.lengthSq()>0) faces.push({tri,normal,triangle:i/3});
  }
  if (!faces.length) throw new TypeError('Surface has no non-degenerate triangles');
  return faces;
}

function nearest(faces, position, {radius,contactMin,contactMax}) {
  if (!finitePoint(position)) throw new TypeError('probe position must be a finite Vector3');
  const point=new Vector3(),delta=new Vector3();
  const best={point:new Vector3()};
  let min=Infinity, positive=false, negative=false;
  for (const {tri,normal,triangle} of faces) {
    tri.closestPointToPoint(position,point);
    delta.subVectors(position,point);
    const d=delta.length(),side=delta.dot(normal);
    if (d>min+SIDE_EPS) continue;
    if (d<min-SIDE_EPS) { positive=false; negative=false; }
    if (d<min) {
      min=d;
      best.point.copy(point);
      best.normal=normal.clone(); best.triangle=triangle;
      best.nearestSide=side;
    }
    positive ||= side>SIDE_EPS;
    negative ||= side < -SIDE_EPS;
  }
  const ambiguous=positive&&negative;
  const signedDistance=ambiguous?null:(negative?-min:min);
  const gap=signedDistance===null?null:signedDistance-radius;
  const state=ambiguous?'ambiguous':gap < -SIDE_EPS?'penetrating':
    gap < contactMin-SIDE_EPS || gap > contactMax+SIDE_EPS?'floating':'contact';
  const withinBand=state==='contact';
  return {...best,distance:min,signedDistance,gap,state,withinBand};
}

/** Sample a sphere against the currently posed, consistently outward-wound triangles.
 * The signed gap describes the nearest oriented patch; no global inside/outside claim.
 */
export function measureSurfaceContact(surface, position, options) {
  return nearest(snapshot(surface),position,band(options));
}

/** Suggest but never apply a world offset. Always validate the returned offset against the posed surface. */
export function suggestSurfaceContact(surface,position,options={}) {
  const settings=band(options);
  const {targetGap=settings.contactMin+(settings.contactMax-settings.contactMin)/2,maxCorrection=.08,
    previousOffset,maxOffsetChange}=options;
  nonnegative(targetGap,'targetGap'); nonnegative(maxCorrection,'maxCorrection');
  if(targetGap<settings.contactMin || targetGap>settings.contactMax) throw new TypeError('targetGap must be inside the contact band');
  if(previousOffset!==undefined && !finitePoint(previousOffset)) throw new TypeError('previousOffset must be a finite Vector3');
  if(maxOffsetChange!==undefined) nonnegative(maxOffsetChange,'maxOffsetChange');

  const poses=snapshot(surface),before=nearest(poses,position,settings);
  const offset=new Vector3();
  if (!before.withinBand && before.state!=='ambiguous') {
    // At a face edge, adjust along the closest point's radial direction where it is
    // outside. When inside, move to the oriented outward side instead.
    const radial=new Vector3().subVectors(position,before.point);
    const direction=before.nearestSide>SIDE_EPS && radial.lengthSq()>0 ? radial.normalize() : before.normal;
    offset.copy(before.point).addScaledVector(direction,settings.radius+targetGap).sub(position);
  }
  offset.clampLength(0,maxCorrection);
  if(previousOffset && maxOffsetChange!==undefined) {
    const step=offset.clone().sub(previousOffset);
    if (step.length()>maxOffsetChange) offset.copy(previousOffset).add(step.clampLength(0,maxOffsetChange));
    offset.clampLength(0,maxCorrection);
  }
  const limitsConflict=Boolean(previousOffset && maxOffsetChange!==undefined &&
    offset.distanceTo(previousOffset)>maxOffsetChange+SIDE_EPS);
  const target=position.clone().add(offset);
  const after=nearest(poses,target,settings);
  return {before,after,offset,target,reached:after.withinBand&&!limitsConflict,limitsConflict};
}
