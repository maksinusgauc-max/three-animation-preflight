// Intentionally broken input: palm floats above at first, then crosses the panel.
import { Mesh, PlaneGeometry, Scene, SphereGeometry } from 'three';
const scene=new Scene();
const panel=new Mesh(new PlaneGeometry(1,1)); panel.name='Panel (+Z exterior)';
const palm=new Mesh(new SphereGeometry(.025)); palm.name='Palm probe';
scene.add(panel,palm);
export default {
  scene, duration:1, fps:12,
  sample(time){palm.position.z=.065-.07*time;},
  surfaceContacts:[{name:'Palm',probe:palm,surface:panel,radius:.025,contactMax:.005}],
};
