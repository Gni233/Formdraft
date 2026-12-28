extends Node3D
# GLB preview with bounded, driven, damped angular springs. No collision solver.
var rig: Skeleton3D
var pose := {}
var links := {}
var elapsed := 0.0
var playing := true
var dynamics := true
var yaw := 0.0
var pitch := 0.05
var target := Vector3.ZERO
var distance := 3.0
var manual := 0.0
var home_distance := 3.0
var camera := Camera3D.new()
var sun := DirectionalLight3D.new()
var info := Label.new()
var stop_file: String
var last_turn := 0.0
var drive := 0.0
var mapped := 0
var labels := {}

func _ready():
    var args := OS.get_cmdline_user_args()
    if args.size() < 2:
        get_tree().quit(2)
        return
    stop_file = args[1]
    if FileAccess.file_exists(stop_file):
        get_tree().quit()
        return
    var io := GLTFDocument.new()
    var state := GLTFState.new()
    if io.append_from_file(args[0], state) != OK:
        get_tree().quit(3)
        return
    var model := io.generate_scene(state)
    if model == null:
        get_tree().quit(4)
        return
    add_child(model)
    var meshes := model.find_children("*","MeshInstance3D",true,false)
    var bounds := AABB()
    var first := true
    for m in meshes:
        var box: AABB = m.global_transform * m.get_aabb()
        bounds = box if first else bounds.merge(box)
        first = false
    target = bounds.get_center()
    distance = maxf(0.2,bounds.get_longest_axis_size()*1.62)
    home_distance = distance
    var skeletons := model.find_children("*","Skeleton3D",true,false)
    if not skeletons.is_empty():
        rig = skeletons[0]
        for i in range(rig.get_bone_count()):
            var n := rig.get_bone_name(i)
            var key := n.to_lower().replace("_",".")
            labels[i] = key
            pose[i] = rig.get_bone_pose_rotation(i)
            if key.begins_with("skirt.") or key.begins_with("pendant.") or key.begins_with("hair"):
                links[i] = Vector2.ZERO
            if key in ["chest","head","spine","upper.arm.l","upper.arm.r"]:
                mapped += 1
    add_child(camera)
    camera.fov = 40
    camera.current = true
    add_child(sun)
    sun.rotation_degrees = Vector3(-38,-36,0)
    sun.light_energy = 1.35
    var env := Environment.new()
    env.background_mode = Environment.BG_COLOR
    env.background_color = Color("#25313c")
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color.WHITE
    env.ambient_light_energy = 0.77
    camera.environment = env
    add_child(info)
    info.position = Vector2(15,12)

func _physics_process(dt):
    if FileAccess.file_exists(stop_file):
        get_tree().quit()
        return
    if playing:
        elapsed += dt
    var turn := manual + 0.14 * sin(1.95*elapsed)
    var rate := (turn-last_turn) / maxf(dt,0.0001)
    var acceleration := clampf((rate-drive)/dt,-5.0,5.0)
    drive = rate
    last_turn = turn
    for i in pose:
        var n: String = labels[i]
        var q: Quaternion = pose[i]
        if n == "chest" or n == "head" or n == "spine":
            var factor := 1.0 if n == "head" else 0.48
            q *= Quaternion(Vector3.UP,turn*factor) * Quaternion(Vector3.RIGHT,0.023*sin(2.45*elapsed))
        elif n in ["upper.arm.l","upper.arm.r"]:
            q *= Quaternion(Vector3.RIGHT,0.065*sin(elapsed*1.95))
        elif links.has(i) and dynamics:
            var k := 24.0 if n.begins_with("hair") else 42.0
            var x: Vector2 = links[i]
            var gain := 0.28 if n.begins_with("skirt.") else 0.8
            x.y += (-gain*acceleration-k*x.x-1.35*sqrt(k)*x.y)*dt
            x.x = clampf(x.x+dt*x.y,-0.10,0.10)
            links[i] = x
            q *= Quaternion(Vector3.RIGHT,x.x)
        rig.set_bone_pose_rotation(i,q)
    camera.position = target + Vector3(sin(yaw)*cos(pitch),sin(pitch),cos(yaw)*cos(pitch))*distance
    camera.look_at(target)
    info.text = "Drag orbit   Wheel zoom   Space motion   A/D pose   L light   P springs   R reset   Esc exit\n"
    info.text += ("Motion " + ("on" if playing else "paused") if mapped else "Static view: no matching rig")
    info.text += "   Spring bones: %d" % (links.size() if dynamics and mapped else 0)

func _unhandled_input(e):
    if e is InputEventMouseMotion and e.button_mask & MOUSE_BUTTON_MASK_LEFT:
        yaw -= e.relative.x*0.01
        pitch = clampf(pitch+e.relative.y*0.01,-1.35,1.35)
    if e is InputEventMouseButton and e.pressed:
        if e.button_index == MOUSE_BUTTON_WHEEL_UP:
            distance *= 0.9
        if e.button_index == MOUSE_BUTTON_WHEEL_DOWN:
            distance *= 1.11
    if e is InputEventKey and e.pressed and not e.echo:
        match e.keycode:
            KEY_ESCAPE: get_tree().quit()
            KEY_SPACE: playing = not playing
            KEY_A: manual = maxf(-0.4,manual-0.08)
            KEY_D: manual = minf(0.4,manual+0.08)
            KEY_L: sun.rotate_y(0.6)
            KEY_P:
                dynamics = not dynamics
                for i in links:
                    links[i] = Vector2.ZERO
            KEY_R:
                elapsed = 0.0
                distance = home_distance
                sun.rotation_degrees = Vector3(-38,-36,0)
                playing = false
                manual = 0.0
                yaw = 0.0
                pitch = 0.05
                last_turn = 0.0
                drive = 0.0
                for i in links:
                    links[i] = Vector2.ZERO
