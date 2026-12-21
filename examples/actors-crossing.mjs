import { BoxGeometry, Group, Mesh, Scene } from 'three';

export default function actorsCrossing() {
 const scene=new Scene();
 const a=new Group(),b=new Group();
 for(const actor of [a,b]){
   const torso=new Mesh(new BoxGeometry(.31,.62,.21));
   torso.name='Torso';torso.position.y=.97;
   const head=new Mesh(new BoxGeometry(.18,.22,.18));
   head.name='Head';head.position.y=1.41;
   actor.add(torso,head);scene.add(actor);
 }
 return {
   scene,actors:[{name:'Courier',object:a},{name:'Guard',object:b}],
   actorPairs:true,substeps:4,duration:1.5,fps:24,pairClearance:.02,maxHits:1,
   sample(time){a.position.x=-.72+time*.96;b.position.x=.72-time*.96;}
 };
}
