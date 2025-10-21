import wx
from wx import glcanvas
from OpenGL.GL import *
import math

# мат часть преобразований
def mat_mul(a, b):
    return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

def mat_vec(m, v):
    return [sum(m[i][j]*v[j] for j in range(4)) for i in range(4)]

def identity():
    return [[1 if i==j else 0 for j in range(4)] for i in range(4)]

def transpose(dx, dy, dz):
    m = identity()
    m[0][3], m[1][3], m[2][3] = dx, dy, dz
    return m

def scale(sx, sy, sz):
    m = identity()
    m[0][0], m[1][1], m[2][2] = sx, sy, sz
    return m

def rot_x(angle):
    m = identity()
    m[1][1], m[1][2] = math.cos(angle), -math.sin(angle)
    m[2][1], m[2][2] = math.sin(angle), math.cos(angle)
    return m

def rot_y(angle):
    m = identity()
    m[0][0], m[0][2] = math.cos(angle), math.sin(angle)
    m[2][0], m[2][2] = -math.sin(angle), math.cos(angle)
    return m

def rot_z(angle):
    m = identity()
    m[0][0], m[0][1] = math.cos(angle), -math.sin(angle)
    m[1][0], m[1][1] = math.sin(angle), math.cos(angle)
    return m

def rot_axis(axis, angle):
    x,y,z = axis
    length = math.sqrt(x*x + y*y + z*z)
    if length == 0: return identity()
    x,y,z = x/length, y/length, z/length
    c, s = math.cos(angle), math.sin(angle)
    mc = 1-c
    m = identity()
    m[0][0] = c + x*x*mc
    m[0][1] = x*y*mc - z*s
    m[0][2] = x*z*mc + y*s
    m[1][0] = y*x*mc + z*s
    m[1][1] = c + y*y*mc
    m[1][2] = y*z*mc - x*s
    m[2][0] = z*x*mc - y*s
    m[2][1] = z*y*mc + x*s
    m[2][2] = c + z*z*mc
    return m

def normalize(v):
    l = math.sqrt(sum(x*x for x in v))
    if l == 0: return tuple(v)
    return tuple(x/l for x in v)

def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],
            a[2]*b[0]-a[0]*b[2],
            a[0]*b[1]-a[1]*b[0])

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def look_at(eye, target, up=(0,1,0)):
    f = normalize((target[0]-eye[0], target[1]-eye[1], target[2]-eye[2]))
    s = normalize(cross(f, up))
    u = cross(s, f)
    m = identity()
    m[0][0], m[0][1], m[0][2] = s
    m[1][0], m[1][1], m[1][2] = u
    m[2][0], m[2][1], m[2][2] = [-f[i] for i in range(3)]
    trans = transpose(-eye[0], -eye[1], -eye[2])
    return mat_mul(m, trans)

# строим букву P
def define_P(depth=0.3, steps=20):
    height, width = 1.0, 0.3
    radius, cx, cy = height/4, -width, height/4
    path = [(-width, -height/2), (-width, height/2)]
    for i in range(steps+1):
        ang = math.pi/2 - math.pi*i/steps
        x = cx + radius*math.cos(ang)
        y = cy + radius*math.sin(ang)
        path.append((x,y))

    verts = [(x,y, depth/2) for x,y in path] + [(x,y,-depth/2) for x,y in path]
    edges = []
    n = len(path)
    for i in range(n-1): edges.append((i,i+1))
    for i in range(n-1): edges.append((i+n,i+1+n))
    for i in range(n): edges.append((i,i+n))

    # Сдвигаем букву в неотрицательные координаты
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    zs = [v[2] for v in verts]
    xmin, ymin, zmin = min(xs), min(ys), min(zs)
    verts_shifted = [(v[0]-xmin, v[1]-ymin, v[2]-zmin) for v in verts]

    # строим грани (квадры) между кольцами (i,i+1,i+n,i+1+n)
    faces = []
    for i in range(n-1):
        a = i
        b = i+1
        c = i+n+1
        d = i+n
        faces.append((a,b,c,d))

    return verts_shifted, edges, faces

class Canvas(glcanvas.GLCanvas):
    def __init__(self, parent):
        super().__init__(parent, -1, attribList=[glcanvas.WX_GL_RGBA, glcanvas.WX_GL_DOUBLEBUFFER])
        self.ctx = glcanvas.GLContext(self)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, lambda e: self.Refresh(False), self.timer)
        self.timer.Start(16)

        # трансформации буквы
        self.scale_factor = 1.0
        self.tx,self.ty,self.tz = 0,0,0
        self.rotation_matrix = identity()
        self.model_matrix = identity()

        # очередь анимаций
        self.animations = []

        # геометрия буквы
        self.verts,self.edges,self.faces = define_P()

        # оси
        self.axes = [((1,0,0),(1,0,0),"X"), ((0,1,0),(0,.6,0),"Y"),
                     ((0,0,1),(0,0,1),"Z")]
        self.show_axes = True

        # флаги для новых кнопок
        self.show_normals = True
        self.show_backfaces = True

        self.Bind(wx.EVT_PAINT, self.paint)
        self.Bind(wx.EVT_SIZE, self.resize)

    def resize(self,e):
        w,h = self.GetClientSize()
        self.SetCurrent(self.ctx)
        glViewport(0,0,w,h)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        glOrtho(0,w,0,h,-1,1)
        glMatrixMode(GL_MODELVIEW)

    def update_model_matrix(self):
        m = scale(self.scale_factor, self.scale_factor, self.scale_factor)
        m = mat_mul(self.rotation_matrix, m)
        m = mat_mul(transpose(self.tx, self.ty, self.tz), m)
        self.model_matrix = m

    def proj(self, m, v, w, h, c=5.0, eps=1e-6):
        view = look_at((1, 1, 1), (0, 0, 0))
        mv = mat_mul(view, m)
        xw, yw, zw, _ = mat_vec(mv, [v[0], v[1], v[2], 1])
        d = c - zw
        if d <= eps:
            return None
        t = c / d
        return (w/2 + t*xw*w/3, h/2 + t*yw*h/3)

    def txt(self, x, y, s):
        glColor3f(0,0,0)
        glRasterPos2f(x,y)
        from OpenGL.GLUT import glutBitmapCharacter, GLUT_BITMAP_HELVETICA_12
        for ch in s:
            glutBitmapCharacter(GLUT_BITMAP_HELVETICA_12, ord(ch))

    def rot_x(self, angle): self.rotation_matrix = mat_mul(rot_x(angle), self.rotation_matrix)
    def rot_y(self, angle): self.rotation_matrix = mat_mul(rot_y(angle), self.rotation_matrix)
    def rot_z(self, angle): self.rotation_matrix = mat_mul(rot_z(angle), self.rotation_matrix)

    def animate_rotation(self, axis, angle, steps=40):
        step = angle / steps
        self.animations.append([axis, angle, step, 0.0])

    def paint(self, e):
        dc = wx.PaintDC(self)
        self.SetCurrent(self.ctx)
        glClearColor(1, 1, 1, 1)
        glClear(GL_COLOR_BUFFER_BIT)
        w, h = self.GetClientSize()

        for anim in self.animations[:]:
            axis, total, step, done = anim
            if abs(done + step) <= abs(total) + 1e-6:
                self.rotation_matrix = mat_mul(rot_axis(axis, step), self.rotation_matrix)
                anim[3] += step
            else:
                self.animations.remove(anim)

        self.update_model_matrix()
        camera = (5.0, 5.0, 5.0)
        glEnable(GL_POLYGON_SMOOTH)

        # список граней с фронтальностью, нормалями и центрами
        face_data = []
        for face in self.faces:
            idx0, idx1, idx2, idx3 = face
            v0 = mat_vec(self.model_matrix, [*self.verts[idx0], 1])[:3]
            v1 = mat_vec(self.model_matrix, [*self.verts[idx1], 1])[:3]
            v2 = mat_vec(self.model_matrix, [*self.verts[idx2], 1])[:3]
            v3 = mat_vec(self.model_matrix, [*self.verts[idx3], 1])[:3]
            a = (v1[0]-v0[0], v1[1]-v0[1], v1[2]-v0[2])
            b = (v2[0]-v0[0], v2[1]-v0[1], v2[2]-v0[2])
            n = cross(a, b)
            nl = math.sqrt(dot(n, n))
            if nl == 0: continue
            n = (n[0]/nl, n[1]/nl, n[2]/nl)
            center = ((v0[0]+v1[0]+v2[0]+v3[0])/4,
                      (v0[1]+v1[1]+v2[1]+v3[1])/4,
                      (v0[2]+v1[2]+v2[2]+v3[2])/4)
            to_cam = (camera[0]-center[0], camera[1]-center[1], camera[2]-center[2])
            front = dot(n, to_cam) > 0
            face_data.append((face, front, n, center))

        # задние грани
        for face, front, _, _ in face_data:
            if front: continue
            if self.show_backfaces:
                # заливка
                pv = [self.proj(self.model_matrix, self.verts[i], w, h) for i in face]
                if None not in pv:
                    glColor3f(1.0, 0.3, 0.3)
                    glBegin(GL_POLYGON)
                    for x, y in pv: glVertex2f(x, y)
                    glEnd()
            # контур (всегда)
            pv = [self.proj(self.model_matrix, self.verts[i], w, h) for i in face]
            if None not in pv:
                glColor3f(.1, .1, .2)
                glBegin(GL_LINE_LOOP)
                for x, y in pv: glVertex2f(x, y)
                glEnd()

        # передние грани
        for face, front, _, _ in face_data:
            if not front: continue
            pv = [self.proj(self.model_matrix, self.verts[i], w, h) for i in face]
            if None in pv: continue
            glColor3f(.6, .7, 1.0)
            glBegin(GL_POLYGON)
            for x, y in pv: glVertex2f(x, y)
            glEnd()
            glColor3f(.1, .1, .2)
            glBegin(GL_LINE_LOOP)
            for x, y in pv: glVertex2f(x, y)
            glEnd()

        # нормали
        if self.show_normals:
            normal_length = 0.2
            glColor3f(0.0, 1.0, 0.0)
            glBegin(GL_LINES)
            for _, _, n, center in face_data:
                end = (center[0]+n[0]*normal_length,
                       center[1]+n[1]*normal_length,
                       center[2]+n[2]*normal_length)
                p1 = self.proj(identity(), center, w, h)
                p2 = self.proj(identity(), end, w, h)
                if p1 and p2:
                    glVertex2f(*p1)
                    glVertex2f(*p2)
            glEnd()

        # оси
        if self.show_axes:
            origin = (0,0,0)
            axis_scale = 1.0
            for vec, col, label in self.axes:
                end3d = (vec[0]*axis_scale, vec[1]*axis_scale, vec[2]*axis_scale)
                p1 = self.proj(identity(), origin, w, h)
                p2 = self.proj(identity(), end3d, w, h)
                if not p1 or not p2: continue
                glColor3f(*col)
                glBegin(GL_LINES)
                glVertex2f(*p1)
                glVertex2f(*p2)
                glEnd()
                self.txt(p2[0]+5, p2[1]+5, label)

        self.SwapBuffers()

    def reset(self):
        self.scale_factor = 1.0
        self.tx, self.ty, self.tz = 0,0,0
        self.rotation_matrix = identity()
        self.model_matrix = identity()
        self.animations.clear()

    def show_matrix(self):
        print("Матрица модели сброшена:")
        for row in self.model_matrix:
            print(row)

class Frame(wx.Frame):
    def __init__(self):
        super().__init__(None, title="CG lab1 Pravdin PI-22", size=(900,900))
        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)
        self.cv = Canvas(panel)
        sizer.Add(self.cv,1,wx.EXPAND)

        grid = wx.GridSizer(6,6,5,5)
        def btn(label, fn):
            b=wx.Button(panel,label=label)
            b.Bind(wx.EVT_BUTTON,fn)
            grid.Add(b,0,wx.EXPAND)

        # перемещения
        btn("X+", lambda e:self.move(.1,0,0)); btn("X-", lambda e:self.move(-.1,0,0))
        btn("Y+", lambda e:self.move(0,.1,0)); btn("Y-", lambda e:self.move(0,-.1,0))
        btn("Z+", lambda e:self.move(0,0,.1)); btn("Z-", lambda e:self.move(0,0,-.1))

        # анимации по диагональным осям
        btn("Axis(1,1,0)+", lambda e:self.cv.animate_rotation((1,1,0), 6.2834))
        btn("Axis(1,1,0)-", lambda e:self.cv.animate_rotation((1,1,0), -6.2834))
        btn("Axis(1,1,1)+", lambda e:self.cv.animate_rotation((1,1,1), 6.2834))
        btn("Axis(1,1,1)-", lambda e:self.cv.animate_rotation((1,1,1), -6.2834))

        # мгновенные вращения
        btn("RotX+", lambda e:self.cv.rot_x(.1)); btn("RotX-", lambda e:self.cv.rot_x(-.1))
        btn("RotY+", lambda e:self.cv.rot_y(.1)); btn("RotY-", lambda e:self.cv.rot_y(-.1))
        btn("RotZ+", lambda e:self.cv.rot_z(.1)); btn("RotZ-", lambda e:self.cv.rot_z(-.1))

        # масштаб
        btn("Scale+", lambda e:self.scale(1.1))
        btn("Scale-", lambda e:self.scale(.9))

        # отображение осей и восстановления
        btn("Toggle Axes", lambda e:self.toggle_axes())
        btn("Toggle Normals", lambda e:self.toggle_normals())
        btn("Toggle Backfaces", lambda e:self.toggle_backfaces())
        btn("Reset", lambda e: self.cv.reset())
        btn("Show Matrix", lambda e: self.cv.show_matrix())

        sizer.Add(grid,0,wx.ALL|wx.EXPAND,10)
        panel.SetSizer(sizer)
        self.Show()

    # управление
    def move(self, dx, dy, dz): self.cv.tx+=dx; self.cv.ty+=dy; self.cv.tz+=dz
    def scale(self, f): self.cv.scale_factor *= f
    def toggle_axes(self): self.cv.show_axes = not self.cv.show_axes
    def toggle_normals(self): self.cv.show_normals = not self.cv.show_normals
    def toggle_backfaces(self): self.cv.show_backfaces = not self.cv.show_backfaces

if __name__=="__main__":
    from OpenGL.GLUT import glutInit
    glutInit()
    app = wx.App(False)
    Frame()
    app.MainLoop()
