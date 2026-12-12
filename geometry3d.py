# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, deterministic spatial models for classroom geometry (no Qt)."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math

KINDS = ("prism", "pyramid", "cylinder", "cone")
HIGHLIGHTS = ("none", "edges", "vertices", "faces")
SECTIONS = ("none", "horizontal", "vertical", "oblique")
SECTION_NORMALS = {"horizontal": (0., 0., 1.), "vertical": (1., 0., 0.), "oblique": (.6, 0., 1.)}


def bounded_number(value, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Expected a finite number")
    return max(minimum, min(maximum, float(value)))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def unit(v):
    length = math.sqrt(dot(v, v))
    if not math.isfinite(length) or length < 1e-12:
        raise ValueError("Expected a nonzero finite normal")
    return tuple(x / length for x in v)


def section_normal(section):
    """Accept legacy direction names or a real, arbitrary plane normal."""
    if isinstance(section, str):
        if section not in SECTION_NORMALS:
            raise ValueError("Unknown section")
        section = SECTION_NORMALS[section]
    if not isinstance(section, (tuple, list)) or len(section) != 3:
        raise ValueError("Expected three normal components")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in section):
        raise ValueError("Expected a finite normal")
    return unit(section)


def section_basis(section):
    normal = section_normal(section)
    reference = (0., 1., 0.) if abs(normal[1]) < .9 else (1., 0., 0.)
    first = unit(cross(normal, reference))
    return first, cross(normal, first)


@dataclass(frozen=True)
class Solid:
    kind: str
    sides: int
    vertices: tuple
    faces: tuple
    face_groups: tuple
    edges: tuple
    boundaries: tuple
    teaching_vertices: tuple
    counts: dict


def make_solid(kind="prism", sides=4, width=2., depth=2., height=2.):
    if kind not in KINDS:
        raise ValueError("Unknown solid")
    if type(sides) is not int or not 3 <= sides <= 12:
        raise ValueError("Base polygon must have 3 to 12 sides")
    width, depth, height = (bounded_number(v, .3, 5.) for v in (width, depth, height))
    curved = kind in ("cylinder", "cone")
    n = 72 if curved else sides
    if n == 4:
        base = [(-width/2, -depth/2), (width/2, -depth/2), (width/2, depth/2), (-width/2, depth/2)]
    else:
        # Circular solids stay circular: depth is irrelevant to their radius.
        base = [(width/2*math.cos(2*math.pi*i/n), (width if curved else depth)/2*math.sin(2*math.pi*i/n)) for i in range(n)]
    vertices = [(x, y, -height/2) for x, y in base]
    faces = [tuple(reversed(range(n)))]
    groups = [0]
    pointy = kind in ("pyramid", "cone")
    if pointy:
        vertices.append((0., 0., height/2))
        faces.extend((i, (i+1)%n, n) for i in range(n))
        groups.extend([1]*n if curved else range(1, n+1))
    else:
        vertices.extend((x, y, height/2) for x, y in base)
        faces.append(tuple(range(n, n*2)))
        groups.append(1)
        faces.extend((i, (i+1)%n, (i+1)%n+n, i+n) for i in range(n))
        groups.extend([2]*n if curved else range(2, n+2))
    mesh_edges = sorted({tuple(sorted((face[i], face[(i+1)%len(face)]))) for face in faces for i in range(len(face))})
    boundaries = [tuple(range(n))]
    if not pointy:
        boundaries.append(tuple(range(n, 2*n)))
    teaching_vertices = ((n,) if pointy else ()) if curved else tuple(range(len(vertices)))
    counts = dict(vertices=len(teaching_vertices), edges=0 if curved else len(mesh_edges),
                  faces=2 if pointy and curved else 3 if curved else len(faces),
                  curved_edges=len(boundaries) if curved else 0,
                  plane_faces=1 if pointy and curved else 2 if curved else len(faces),
                  curved_faces=1 if curved else 0)
    return Solid(kind, sides, tuple(vertices), tuple(faces), tuple(groups),
                 () if curved else tuple(mesh_edges), tuple(boundaries) if curved else (),
                 tuple(teaching_vertices), counts)


def section_polygon(solid, section="horizontal", offset=0.):
    """Intersect a convex solid with a plane; return ordered real 3-D points.

    Curved surfaces use a fine circle approximation for rendering only. The
    teaching counts above never derive from that tessellation.
    """
    if section == "none":
        return ()
    normal = section_normal(section)
    offset = bounded_number(offset, -5., 5.)
    if solid.kind in ("cylinder", "cone"):
        return _curved_section(solid, normal, offset)
    points = []
    edges = {tuple(sorted((face[i], face[(i+1)%len(face)]))) for face in solid.faces for i in range(len(face))}

    def add(point):
        if not any(dot(sub(point, old), sub(point, old)) < 1e-12 for old in points):
            points.append(tuple(point))

    for ia, ib in sorted(edges):
        a, b = solid.vertices[ia], solid.vertices[ib]
        da, db = dot(normal, a)-offset, dot(normal, b)-offset
        if abs(da) < 1e-9:
            add(a)
        if abs(db) < 1e-9:
            add(b)
        if da * db < -1e-16:
            t = da / (da-db)
            add(tuple(x+t*(y-x) for x, y in zip(a, b)))
    if len(points) < 3:
        return ()
    center = tuple(sum(point[i] for point in points)/len(points) for i in range(3))
    axis, other = section_basis(normal)
    points.sort(key=lambda point: math.atan2(dot(sub(point, center), other), dot(sub(point, center), axis)))
    # Remove collinear tessellation points (e.g. a vertical cylinder rectangle).
    changed = True
    while changed and len(points) > 3:
        changed = False
        for i in range(len(points)):
            a, b, c = points[i-1], points[i], points[(i+1)%len(points)]
            normal_at = cross(sub(b, a), sub(c, b))
            if dot(normal_at, normal_at) < 1e-16:
                points.pop(i)
                changed = True
                break
    return tuple(points)


def _curved_section(solid, normal, offset):
    """Sample the analytic surface, including exact intersections with caps.

    Render tessellation is not used for the cut: every returned point is on
    the cylinder/cone itself, including the endpoints of straight cap chords.
    """
    radius = max(math.hypot(x, y) for x, y, z in solid.vertices)
    bottom = min(p[2] for p in solid.vertices)
    top = max(p[2] for p in solid.vertices)
    height = top-bottom
    a, b, c = normal
    lateral = math.hypot(a, b)
    phase = math.atan2(b, a)

    def cap_angles(z):
        if lateral < 1e-12:
            return []
        ratio = (offset-c*z)/(radius*lateral)
        if abs(ratio) > 1+1e-10:
            return []
        angle = math.acos(max(-1., min(1., ratio)))
        return [(phase-angle) % math.tau, (phase+angle) % math.tau]

    points = []
    if solid.kind == "cylinder" and abs(c) < 1e-10:
        angles = cap_angles(bottom)
        if len(angles) != 2 or abs(math.sin((angles[0]-angles[1])/2)) < 1e-9:
            return ()
        points = [(radius*math.cos(t), radius*math.sin(t), z) for z in (bottom, top) for t in angles]
    elif solid.kind == "cone" and abs(offset-c*top) < 1e-10:
        angles = cap_angles(bottom)
        if len(angles) != 2 or abs(math.sin((angles[0]-angles[1])/2)) < 1e-9:
            return ()
        points = [(0., 0., top)]+[(radius*math.cos(t), radius*math.sin(t), bottom) for t in angles]
    else:
        angles = sorted(set([math.tau*i/144 for i in range(144)]+cap_angles(bottom)+
                            (cap_angles(top) if solid.kind == "cylinder" else [])))
        # Include a midpoint of every interval, even when a tiny surviving arc
        # falls wholly between two regular rendering samples.
        angles += [(t+(angles[(i+1)%len(angles)]+(math.tau if i==len(angles)-1 else 0)))/2
                   for i, t in enumerate(angles)]
        for angle in angles:
            cosine, sine = math.cos(angle), math.sin(angle)
            if solid.kind == "cylinder":
                r = radius
                z = (offset-radius*(a*cosine+b*sine))/c
            else:
                denominator = a*cosine+b*sine-c*height/radius
                if abs(denominator) < 1e-12:
                    continue
                r = (offset-c*top)/denominator
                z = top-height*r/radius
                if r <= 1e-10 or r > radius+1e-9:
                    continue
            if bottom-1e-9 <= z <= top+1e-9:
                point = (r*cosine, r*sine, z)
                if not any(math.dist(point, previous) < 1e-9 for previous in points):
                    points.append(point)
    if len(points) < 3:
        return ()
    center = tuple(sum(p[i] for p in points)/len(points) for i in range(3))
    first, second = section_basis(normal)
    points.sort(key=lambda p: math.atan2(dot(sub(p, center), second), dot(sub(p, center), first)))
    return tuple(points)


def section_limits(solid, section):
    """Plane offsets at the actual two supporting planes of this solid."""
    normal = section_normal(section)
    if solid.kind in ("cylinder", "cone"):
        radius = max(math.hypot(x,y) for x,y,z in solid.vertices)
        bottom, top = min(p[2] for p in solid.vertices), max(p[2] for p in solid.vertices)
        span = radius*math.hypot(normal[0],normal[1])
        values = [normal[2]*bottom-span,normal[2]*bottom+span]
        values.extend([normal[2]*top] if solid.kind=="cone" else [normal[2]*top-span,normal[2]*top+span])
        return min(values), max(values)
    values = [dot(point, normal) for point in solid.vertices]
    return min(values), max(values)


def flatten_section(points, section):
    """An orthonormal basis preserves the lengths and angles of the real cut."""
    if not points:
        return ()
    a, b = section_basis(section)
    return tuple((dot(point, a), dot(point, b)) for point in points)


@dataclass(frozen=True)
class SectionResult:
    shape: str
    points: tuple
    flat: tuple
    sides: int = 0
    curve: str = ""
    straight_edges: int = 0


def describe_section(solid, section="horizontal", offset=0.):
    """Classify the finite intersection, not an unbounded ideal cone/cylinder.

    A conic clipped by a base is a curved region with straight boundaries; it
    must not be labelled a whole ellipse. Rendering samples are never sides.
    """
    points = section_polygon(solid, section, offset)
    flat = flatten_section(points, section) if points else ()
    if not points:
        return SectionResult("empty", points, flat)
    curved = solid.kind in ("cylinder", "cone")
    normal = section_normal(section)
    if curved and math.hypot(normal[0],normal[1]) < 1e-10:
        return SectionResult("circle", points, flat, curve="circle")
    through_apex = (solid.kind == "cone" and
                    abs(dot(normal, solid.vertices[solid.teaching_vertices[0]])-offset) < 1e-8)
    straight_cut = solid.kind == "cylinder" and abs(normal[2]) < 1e-10 or through_apex
    if curved and not straight_cut:
        bottom = min(point[2] for point in solid.vertices)
        top = max(point[2] for point in solid.vertices)
        cap_edges = sum(any(abs(a[2]-z)<1e-8 and abs(b[2]-z)<1e-8 for z in (bottom, top))
                        for a,b in zip(points, points[1:]+points[:1]))
        curve = "ellipse"
        if solid.kind == "cone":
            radius = max(math.hypot(x,y) for x,y,z in solid.vertices)
            # Substituting the plane in x²+y²=(R/H)²(top-z)² gives
            # this discriminant. Vertical off-axis cuts are hyperbolic.
            discriminant = normal[2]**2-(radius/(top-bottom))**2*(normal[0]**2+normal[1]**2)
            curve = "parabola" if abs(discriminant)<1e-9 else "ellipse" if discriminant>0 else "hyperbola"
        return SectionResult("curved_region" if cap_edges else curve, points, flat,
                             curve=curve, straight_edges=cap_edges)
    vectors = [sub(b,a) for a,b in zip(points, points[1:]+points[:1])]
    lengths = [dot(v,v) for v in vectors]
    parallel = lambda a,b: dot(cross(a,b),cross(a,b)) <= 1e-12*dot(a,a)*dot(b,b)
    shape = "polygon"
    if len(points) == 3:
        shape = "triangle"
    elif len(points) == 4:
        right = all(abs(dot(vectors[i-1],vectors[i])) <= 1e-6*math.sqrt(lengths[i-1]*lengths[i])
                    for i in range(4))
        equal = max(lengths)-min(lengths) <= 1e-6*max(lengths)
        pairs = sum(parallel(vectors[i],vectors[i+2]) for i in range(2))
        shape = ("square" if equal else "rectangle") if right else (
            "rhombus" if equal else "parallelogram") if pairs == 2 else "trapezoid" if pairs == 1 else "polygon"
    return SectionResult(shape, points, flat, sides=len(points))


@dataclass(frozen=True)
class SectionChoice:
    target: str
    normal: tuple
    offset: float
    result: SectionResult


def section_target(result):
    return "polygon_"+str(result.sides) if result.shape == "polygon" else result.shape


TRIANGLE_TARGETS = ("triangle_equilateral", "triangle_isosceles", "triangle_right",
                    "triangle_isosceles_right", "triangle_acute", "triangle_obtuse")


def triangle_properties(result):
    """Independent side/angle classifications of a nondegenerate true cut.

    Equal sides and right angles use a relative squared-length tolerance, so
    changing the size or the camera does not change the classification.
    """
    if result.shape != "triangle" or len(result.points) != 3:
        return "", ""
    vectors = [sub(b,a) for a,b in zip(result.points,result.points[1:]+result.points[:1])]
    lengths = sorted(dot(v,v) for v in vectors)
    scale = lengths[-1]
    area_vector = cross(vectors[0],vectors[1])
    if scale <= 1e-20 or lengths[0] <= scale*1e-16 or dot(area_vector,area_vector) <= scale*scale*1e-16:
        return "", ""
    tolerance = scale*1e-7
    equal = [abs(lengths[i]-lengths[j]) <= tolerance for i,j in ((0,1),(1,2),(0,2))]
    sides = "equilateral" if all(equal) else "isosceles" if any(equal) else "scalene"
    difference = lengths[0]+lengths[1]-lengths[2]
    angles = "right" if abs(difference) <= tolerance else "acute" if difference > 0 else "obtuse"
    return sides, angles


def section_targets(result):
    """All supported target labels; triangle side and angle types overlap."""
    if result.shape == "empty":
        return ()
    if result.shape != "triangle":
        return (section_target(result),)
    sides,angles = triangle_properties(result)
    if not sides:
        return ()
    labels = ["triangle"]
    if sides == "equilateral":
        labels.append("triangle_equilateral")
    if sides in ("equilateral","isosceles"):
        labels.append("triangle_isosceles")
    labels.append("triangle_"+angles)
    if sides == "isosceles" and angles == "right":
        labels.append("triangle_isosceles_right")
    return tuple(labels)


def section_matches_target(result, target):
    return target in section_targets(result)


def _polynomial_roots(coefficients):
    """Real roots of small polynomials, isolated by derivative roots.

    The constructions below solve metric equations; they do not search for a
    nearly matching named shape on a coarse grid of plane directions.
    """
    coefficients = list(coefficients)
    scale = max(map(abs,coefficients),default=0.)
    if not scale:
        return ()
    coefficients = [value/scale for value in coefficients]
    while len(coefficients)>1 and abs(coefficients[-1])<1e-13:
        coefficients.pop()
    degree = len(coefficients)-1
    if degree == 0:
        return ()
    if degree == 1:
        return (-coefficients[0]/coefficients[1],)
    if degree == 2:
        c,b,a = coefficients
        discriminant = b*b-4*a*c
        if discriminant < -1e-12:
            return ()
        root = math.sqrt(max(0.,discriminant))
        q = -.5*(b+math.copysign(root,b))
        return (-b/(2*a),) if abs(q)<1e-15 else tuple(sorted(set((q/a,c/q))))
    bound = 1+max(abs(value/coefficients[-1]) for value in coefficients[:-1])
    stationary = [root for root in _polynomial_roots([i*value for i,value in enumerate(coefficients)][1:])
                  if -bound < root < bound]
    def value(x):
        total = 0.
        for coefficient in reversed(coefficients):
            total = total*x+coefficient
        return total
    roots = []
    for root in stationary:
        error_scale = sum(abs(coefficient)*abs(root)**i for i,coefficient in enumerate(coefficients))
        if abs(value(root)) <= 1e-11*max(1.,error_scale):
            roots.append(root)
    cuts = [-bound]+stationary+[bound]
    for low,high in zip(cuts,cuts[1:]):
        at_low,at_high = value(low),value(high)
        if at_low*at_high >= 0:
            continue
        for _ in range(70):
            middle = (low+high)/2
            at_middle = value(middle)
            if at_low*at_middle <= 0:
                high = middle
            else:
                low,at_low = middle,at_middle
        roots.append((low+high)/2)
    return tuple(sorted(set(roots)))


def _equal_distance_polynomial(a,b,numerator,denominator):
    # With t1=1, t2=r, t3=N(r)/D(r), equality of the two sides at
    # point 1 is (r²-2ar)D² - N² + 2bND = 0.
    def multiply(first,second):
        product = [0.]*(len(first)+len(second)-1)
        for i,x in enumerate(first):
            for j,y in enumerate(second):
                product[i+j] += x*y
        return product
    terms = [(1.,multiply((0.,-2*a,1.),multiply(denominator,denominator))),
             (-1.,multiply(numerator,numerator)),(2*b,multiply(numerator,denominator))]
    coefficients = [0.]*max(len(values) for factor,values in terms)
    for factor,values in terms:
        for i,value in enumerate(values):
            coefficients[i] += factor*value
    return coefficients


def _triangle_plane_candidates(solid):
    """Metric constructions on actual faces/edges, verified again by clipping."""
    vertices = solid.vertices
    bottom,top = min(p[2] for p in vertices),max(p[2] for p in vertices)
    height = top-bottom

    def apex_chord(distance):
        normal = section_normal((height,0.,distance))
        return normal,normal[2]*top

    if solid.kind == "cone":
        radius = max(math.hypot(x,y) for x,y,z in vertices)
        yield apex_chord(.8*radius)
        for factor in (3.,1.):
            squared = (factor*radius*radius-height*height)/(factor+1)
            if squared >= -1e-12 and height <= math.sqrt(factor)*radius+1e-12:
                yield apex_chord(math.sqrt(max(0.,squared)))
        return
    if solid.kind == "cylinder":
        return

    edges = {tuple(sorted((a,b))) for face in solid.faces for a,b in zip(face,face[1:]+face[:1])}
    neighbours = {i:[] for i in range(len(vertices))}
    for a,b in edges:
        neighbours[a].append(b)
        neighbours[b].append(a)
    for index,adjacent in neighbours.items():
        if len(adjacent) != 3:
            continue
        origin = vertices[index]
        rays = [unit(sub(vertices[i],origin)) for i in sorted(adjacent)]

        def corner_plane(order,ratios):
            if any(not math.isfinite(ratio) or ratio <= 1e-8 for ratio in ratios):
                return None
            points = [tuple(ratio*v for v in rays[i]) for i,ratio in zip(order,ratios)]
            raw = cross(sub(points[1],points[0]),sub(points[2],points[0]))
            if dot(raw,raw) < 1e-20:
                return None
            normal = unit(raw)
            if dot(normal,points[0]) < 0:
                normal = tuple(-v for v in normal)
            distances = [dot(normal,sub(point,origin)) for i,point in enumerate(vertices) if i!=index]
            if min(distances) <= 1e-9:
                return None
            # Inside the first supporting-vertex event the cut intersects
            # exactly these three edges. Use a visible but nondegenerate size.
            return normal,dot(normal,origin)+.65*min(distances)

        for order in ((0,1,2),(1,2,0),(2,0,1)):
            u,v,w = (rays[i] for i in order)
            a,b,c = dot(u,v),dot(u,w),dot(v,w)
            ratios = [(1.,1.,1.)]
            for r in (1.,max(1.,2*a+1.)):
                discriminant = b*b+r*r-2*a*r
                if discriminant >= 0:
                    for s in (b+math.sqrt(discriminant),b-math.sqrt(discriminant)):
                        ratios.append((1.,r,s))
            # At point u, the right-angle equation is r*s*c-r*a-s*b+1=0.
            critical = sorted(set([0.]+([1/a] if a>1e-10 else [])+
                                  ([b/c] if abs(c)>1e-10 and b/c>0 else [])))
            trial = [(low+high)/2 for low,high in zip(critical,critical[1:])]
            trial += [max(1.,2*critical[-1]),1.]
            for r in trial:
                denominator = r*c-b
                if abs(denominator)>1e-10:
                    ratios.append((1.,r,(r*a-1)/denominator))
                elif abs(r*a-1)<1e-10:
                    ratios.append((1.,r,1.))
            # Equal-side equations plus either equilateral or right-angle
            # constraints reduce to a quartic in the positive ray ratio r.
            for equilateral,numerator,denominator in (
                    (True,(1.,0.,-1.),(2*b,-2*c)),
                    (False,(-1.,a),(-b,c))):
                for r in _polynomial_roots(_equal_distance_polynomial(a,b,numerator,denominator)):
                    if r <= 1e-8:
                        continue
                    n = sum(value*r**i for i,value in enumerate(numerator))
                    d = sum(value*r**i for i,value in enumerate(denominator))
                    if abs(d)>1e-9:
                        ratios.append((1.,r,n/d))
                    elif abs(n)<1e-8:
                        discriminant = b*b+r*r-2*a*r
                        if discriminant >= 0:
                            ratios.extend((1.,r,b+sign*math.sqrt(discriminant)) for sign in (-1,1))
            for ratio in ratios:
                plane = corner_plane(order,ratio)
                if plane is not None:
                    yield plane

    base = vertices[:solid.sides]
    if solid.kind == "pyramid":
        # The base is symmetric about y=0. Its chord at x=d has endpoints
        # (d,+/-q(d)); q is linear along each upper base edge. Together with
        # the apex these form an exact isosceles triangle, with equilateral
        # and right cases determined by 3*q²=H²+d² and q²=H²+d².
        for first,second in zip(base,base[1:]+base[:1]):
            if first[1]<-1e-9 or second[1]<-1e-9 or abs(second[0]-first[0])<1e-10:
                continue
            low,high = sorted((first[0],second[0]))
            slope = (second[1]-first[1])/(second[0]-first[0])
            intercept = first[1]-slope*first[0]
            cuts = [low,high]
            for factor in (1.,3.):
                roots = _polynomial_roots((factor*intercept*intercept-height*height,
                                          2*factor*slope*intercept,factor*slope*slope-1))
                for root in roots:
                    if low-1e-9<=root<=high+1e-9:
                        cuts.append(root)
                        yield apex_chord(root)
            cuts = sorted(cuts)
            for a,b in zip(cuts,cuts[1:]):
                if b-a>1e-8:
                    yield apex_chord((a+b)/2)
    elif solid.sides == 3:
        # A plane meeting all three vertical edges has squared side lengths
        # |p_i-p_j|²+(z_i-z_j)². Solve those equations, then reject any solution
        # whose height span exceeds this particular finite prism.
        def raised_plane(order,heights):
            span = max(heights)-min(heights)
            if span>height+1e-9:
                return None
            center = (max(heights)+min(heights))/2
            points = [(base[i][0],base[i][1],z-center+(bottom+top)/2) for i,z in zip(order,heights)]
            normal = unit(cross(sub(points[1],points[0]),sub(points[2],points[0])))
            return normal,dot(normal,points[0])
        for order in ((0,1,2),(1,2,0),(2,0,1)):
            p,q,r = (base[i] for i in order)
            u,v = sub(q,p),sub(r,p)
            a,b,c = dot(u,u),dot(v,v),dot(sub(r,q),sub(r,q))
            product = dot(u,v)
            heights = [(0.,-height/2,height/2),(0.,height,height),(0.,0.,0.)]
            if product>0:
                heights.append((0.,math.sqrt(product),-math.sqrt(product)))
            elif product<0:
                heights.append((0.,math.sqrt(-product),math.sqrt(-product)))
            heights.append((0.,math.sqrt(max(0.,b-a)),math.sqrt(max(0.,a-b))))
            for squared in _polynomial_roots((-product*product,b-a,1.)):
                if squared>1e-12:
                    y = math.sqrt(squared)
                    heights.append((0.,-product/y,y))
            for squared in _polynomial_roots(((c-a)**2,2*(c-a)-4*(b-a),-3.)):
                if squared>1e-12:
                    y = math.sqrt(squared)
                    heights.append((0.,(squared+c-a)/(2*y),y))
            for values in heights:
                plane = raised_plane(order,values)
                if plane is not None:
                    yield plane


def section_position_limits(solid, choice):
    """Usable connected translation range for this particular cutting plane.

    Topology changes at vertices/cap tangencies; equal-sided quadrilaterals
    also need metric breakpoints. Never cross a different shape to reach a
    second valid range. A shape possible only at one offset stays fixed.
    """
    return _section_position_limits(solid.kind, solid.sides, solid.vertices,
                                    solid.faces, solid.teaching_vertices, choice)


def _section_position_events(solid, normal):
    if solid.kind in ("cylinder", "cone"):
        radius = max(math.hypot(x, y) for x, y, z in solid.vertices)
        bottom, top = min(p[2] for p in solid.vertices), max(p[2] for p in solid.vertices)
        lateral = math.hypot(normal[0], normal[1])
        events = [normal[2]*bottom-radius*lateral, normal[2]*bottom+radius*lateral]
        if solid.kind == "cone":
            events.append(normal[2]*top)
        else:
            events.extend((normal[2]*top-radius*lateral, normal[2]*top+radius*lateral))
            if abs(normal[2]) < 1e-10 and top-bottom <= 2*radius:
                square_offset = lateral*math.sqrt(max(0., radius*radius-(top-bottom)**2/4))
                events.extend((-square_offset, square_offset))
        return sorted(set(events))

    levels = sorted(set(dot(normal, point) for point in solid.vertices))
    events = list(levels)
    edges = {tuple(sorted((a, b))) for face in solid.faces for a, b in zip(face, face[1:]+face[:1])}
    first_axis, second_axis = section_basis(normal)
    for low, high in zip(levels, levels[1:]):
        if high-low < 1e-9:
            continue
        middle = (low+high)/2
        moving_points = []
        for ia, ib in sorted(edges):
            a, b = solid.vertices[ia], solid.vertices[ib]
            da, db = dot(normal, a), dot(normal, b)
            if not min(da, db) < middle < max(da, db):
                continue
            point = tuple(x+(middle-da)/(db-da)*(y-x) for x, y in zip(a, b))
            velocity = tuple((high-low)*(y-x)/(db-da) for x, y in zip(a, b))
            moving_points.append((point, velocity))
        count = len(moving_points)
        if count not in (3,4):
            continue
        # Inside a topology interval each vertex and each edge length varies
        # linearly with offset. Edge directions, hence angles, stay constant.
        # Track each point by its solid edge; angular sorting at two offsets
        # can rotate the starting index and conceal an isolated square.
        center = tuple(sum(p[i] for p, velocity in moving_points)/count for i in range(3))
        moving_points.sort(key=lambda item: math.atan2(dot(sub(item[0], center), second_axis),
                                                       dot(sub(item[0], center), first_axis)))
        lengths, slopes, squared = [], [], []
        for (a, va), (b, vb) in zip(moving_points, moving_points[1:]+moving_points[:1]):
            vector = sub(b, a)
            length = math.sqrt(dot(vector, vector))
            lengths.append(length)
            velocity = sub(vb,va)
            slopes.append(dot(vector, velocity)/length)
            squared.append((dot(vector,vector),2*dot(vector,velocity),dot(velocity,velocity)))
        if count == 3:
            equations = [tuple(squared[i][j]-squared[k][j] for j in range(3))
                         for i,k in ((0,1),(1,2),(0,2))]
            equations += [tuple(sum(squared[k][j] for k in range(3))-2*squared[i][j] for j in range(3))
                          for i in range(3)]
            for equation in equations:
                for relative in _polynomial_roots(equation):
                    if -.5 < relative < .5:
                        events.append(middle+(high-low)*relative)
            continue
        for edge in range(1, 4):
            slope = slopes[edge]-slopes[0]
            if abs(slope) < 1e-10*max(lengths):
                continue
            fraction = .5-(lengths[edge]-lengths[0])/slope
            if 0 < fraction < 1:
                events.append(low+(high-low)*fraction)
    return sorted(set(events))


@lru_cache(maxsize=128)
def _section_position_limits(kind, sides, vertices, faces, teaching_vertices, choice):
    solid = Solid(kind, sides, vertices, faces, (), (), (), teaching_vertices, {})
    normal, origin = section_normal(choice.normal), choice.offset

    @lru_cache(maxsize=None)
    def matches(offset):
        result = describe_section(solid, normal, offset)
        if not section_matches_target(result,choice.target):
            return False
        area = abs(sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(result.flat, result.flat[1:]+result.flat[:1])))/2
        return area > 1e-8

    if not matches(origin):
        raise ValueError("Section choice does not match this solid")
    events = _section_position_events(solid, normal)
    span = events[-1]-events[0]
    # Merge nearly coincident vertex/metric events before choosing intervals.
    levels = [events[0]]
    for value in events[1:]:
        if value-levels[-1] > max(1e-9, span*1e-9):
            levels.append(value)
    intervals = []
    for low, high in zip(levels, levels[1:]):
        if not all(matches(low+(high-low)*fraction) for fraction in (.25, .5, .75)):
            continue
        if intervals and abs(intervals[-1][1]-low) < 1e-10 and matches(low):
            intervals[-1] = (intervals[-1][0], high)
        else:
            intervals.append((low, high))
    for low, high in intervals:
        if low-1e-9 <= origin <= high+1e-9:
            # Stay visibly clear of disappearing edges, tangencies and the
            # classifier's floating-point tolerance around special shapes.
            padding = max((high-low)*.02, span*1e-5)
            low, high = min(origin, low+padding), max(origin, high-padding)
            if high-low > span*1e-5 and matches(low) and matches(high):
                return low, high
    return origin, origin


def section_choices(solid):
    """Return only shapes backed by a nondegenerate cut of this exact solid.

    The catalogue stores plane witnesses, never a detached 2-D illustration.
    Search is cached by geometry; camera and display changes do not redo it.
    """
    return _section_choices(solid.kind, solid.sides, solid.vertices, solid.faces, solid.teaching_vertices)


@lru_cache(maxsize=48)
def _section_choices(kind, sides, vertices, faces, teaching_vertices):
    solid = Solid(kind, sides, vertices, faces, (), (), (), teaching_vertices, {})
    choices, quality = {}, {}

    def add(normal, offset=0.):
        normal = section_normal(normal)
        result = describe_section(solid, normal, offset)
        if not result.points:
            return
        area = abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in
                       zip(result.flat,result.flat[1:]+result.flat[:1])))/2
        if area < 1e-7:
            return
        score = area
        if result.sides:
            lengths = [math.dist(a,b) for a,b in zip(result.points,result.points[1:]+result.points[:1])]
            score *= math.sqrt(min(lengths)/max(lengths))
        elif result.shape == "ellipse":
            xs,ys = zip(*result.flat)
            spans = (max(xs)-min(xs),max(ys)-min(ys))
            score *= (max(spans)/min(spans)-1)**2
        triangle_sides,triangle_angles = triangle_properties(result)
        for key in section_targets(result):
            # A box's corner triangle has positive scalar products at all
            # three vertices. Do not advertise a near-right numerical limit
            # as a genuine right-angle cut.
            if kind == "prism" and sides == 4 and key in (
                    "triangle_right","triangle_isosceles_right","triangle_obtuse"):
                continue
            preferred = int((key == "triangle_isosceles" and triangle_sides == "isosceles") or
                            (key in ("triangle_acute","triangle_right","triangle_obtuse") and triangle_sides == "scalene"))
            old_preferred,old_score = quality.get(key,(-1,0.))
            if preferred > old_preferred or preferred == old_preferred and score > old_score+1e-8:
                choices[key] = SectionChoice(key,normal,offset,result)
                quality[key] = preferred,score

    bottom, top = min(p[2] for p in vertices), max(p[2] for p in vertices)
    height = top-bottom
    add((0,0,1))
    for normal,offset in _triangle_plane_candidates(solid):
        add(normal,offset)
    if kind in ("cylinder", "cone"):
        radius = max(math.hypot(x,y) for x,y,z in vertices)
        add((1,0,0))
        slope = min(.65,height/(4*radius))
        normal = section_normal((slope,0,1))
        add(normal)
        add(normal,normal[2]*(bottom+min(height*.1,radius*slope*.5)))
        if kind == "cone":
            normal = section_normal((.65*height/radius,0,1))
            add(normal,normal[2]*(top-.8*height*.35))
        if kind == "cylinder":
            for fraction in (.35,.65):
                add((1,0,0),radius*fraction)
            if height <= 2*radius+1e-10:
                add((1,0,0),math.sqrt(max(0.,radius*radius-height*height/4)))
    else:
        base = vertices[:sides]
        # Affine scaling keeps the topology search useful for both very tall
        # and very flat solids. Include face symmetry directions explicitly.
        width = max(p[0] for p in base)-min(p[0] for p in base)
        depth = max(p[1] for p in base)-min(p[1] for p in base)
        add((1/width,-1/depth,1/height))
        add((1/width,1/depth,1/height))
        if kind == "pyramid" and sides == 3:
            # A tetrahedron's opposite-edge parallel slices are parallelograms.
            # Perpendicular opposite edges give rectangles; their lengths vary
            # linearly in opposite directions, so one slice is an exact square.
            for i in range(3):
                a,b,c = base[i],base[(i+1)%3],base[(i+2)%3]
                first,second = sub(b,a),sub(vertices[-1],c)
                normal = section_normal(cross(first,second))
                low,high = dot(normal,a),dot(normal,c)
                add(normal,(low+high)/2)
                length_a,length_b = math.sqrt(dot(first,first)),math.sqrt(dot(second,second))
                ratio = length_a/(length_a+length_b)
                add(normal,low*(1-ratio)+high*ratio)
        directions = {(math.cos(math.pi*i/12),math.sin(math.pi*i/12)) for i in range(12)}
        directions.add((math.cos(.137),math.sin(.137)))
        for a,b in zip(base,base[1:]+base[:1]):
            edge = sub(b,a)
            length = math.hypot(edge[0],edge[1])
            directions.add((-edge[1]/length,edge[0]/length))
        for x,y in sorted(directions):
            for slope in (0.,.35,1.,2.5):
                normal = section_normal((x/width,y/depth,slope/height))
                levels = sorted(set(round(dot(normal,p),11) for p in vertices))
                add(normal)
                for low,high in zip(levels,levels[1:]):
                    if high-low > 1e-7:
                        add(normal,(low+high)/2)
                if kind == "pyramid":
                    add(normal,dot(normal,vertices[-1]))
            if kind == "prism":
                lateral_levels = sorted(dot((x/width,y/depth,0),p) for p in base)
                lower = (lateral_levels[0]+lateral_levels[1])/2
                upper = (lateral_levels[-2]+lateral_levels[-1])/2
                raw = (x/width,y/depth,(upper-lower)/height)
                magnitude = math.sqrt(dot(raw,raw))
                add(raw,((upper+lower)/2+raw[2]*(bottom+top)/2)/magnitude)
                # Every vertical cut is a rectangle. Find a chord of length H
                # exactly when the base admits one, producing a true square.
                normal = section_normal((x,y,0))
                levels = sorted(set(dot(normal,p) for p in base))
                samples = []
                for offset in levels[1:-1]+[(a+b)/2 for a,b in zip(levels,levels[1:])]:
                    result = describe_section(solid,normal,offset)
                    if result.sides == 4:
                        lengths = [math.dist(a,b) for a,b in zip(result.points,result.points[1:]+result.points[:1])]
                        chord = next((length for a,b,length in zip(result.points,result.points[1:]+result.points[:1],lengths)
                                      if abs(a[2]-b[2]) < 1e-8),0.)
                        samples.append((chord,offset))
                if samples:
                    chord, peak = max(samples)
                    if chord >= height-1e-9:
                        low, high = levels[0],peak
                        for _ in range(45):
                            middle = (low+high)/2
                            points = section_polygon(solid,normal,middle)
                            length = max((math.dist(a,b) for a,b in zip(points,points[1:]+points[:1])
                                          if abs(a[2]-b[2]) < 1e-8),default=0.)
                            if length < height:
                                low = middle
                            else:
                                high = middle
                        add(normal,(low+high)/2)
        if kind == "prism" and sides == 4:
            # A box always admits a square: keep its middle-length axis and
            # tilt a chord across the shortest/longest rectangle to that length.
            dimensions = (width,depth,height)
            shortest,middle,longest = sorted(range(3),key=lambda i: dimensions[i])
            normal = [0.,0.,0.]
            cosine = dimensions[shortest]/dimensions[middle]
            normal[shortest] = -math.sqrt(max(0.,1-cosine*cosine))
            normal[longest] = cosine
            add(tuple(normal))
    order = ["triangle",*TRIANGLE_TARGETS,"square","rectangle","trapezoid","parallelogram","rhombus"]
    order += ["polygon_"+str(n) for n in range(4,15)]
    order += ["circle","ellipse","curved_region"]
    return tuple(choices[key] for key in order if key in choices)


@dataclass
class Camera:
    yaw: float = -32.
    elevation: float = 24.
    scale: float = 1.
    pan_x: float = 0.
    pan_y: float = 0.

    def project(self, point):
        yaw, elev = math.radians(self.yaw), math.radians(self.elevation)
        x, y, z = point
        x, y = x*math.cos(yaw)-y*math.sin(yaw), x*math.sin(yaw)+y*math.cos(yaw)
        return (x*self.scale+self.pan_x,
                (z*math.cos(elev)+y*math.sin(elev))*self.scale+self.pan_y,
                -y*math.cos(elev)+z*math.sin(elev))

    def rotate(self, dx, dy):
        self.yaw = (self.yaw + bounded_number(dx, -1000, 1000)*.6) % 360
        self.elevation = max(-85., min(85., self.elevation + bounded_number(dy, -1000, 1000)*.5))

    def zoom(self, factor):
        self.scale = max(.25, min(4., self.scale*bounded_number(factor, .1, 10.)))

    def set_view(self, view):
        views = {"front": (0.,0.), "side": (-90.,0.), "top": (0.,90.)}
        if view not in views:
            raise ValueError("Unknown orthographic view")
        self.yaw, self.elevation = views[view]
        self.pan_x = self.pan_y = 0.


class CubeArrangement:
    """6×6×6 integer-grid stacks. Editing never creates unsupported floating cubes."""
    SIZE = 6

    def __init__(self, cells=()):
        self.cells = set()
        incoming = set()
        for cell in cells:
            incoming.add(self._coordinate(cell))
        if len(incoming) > self.SIZE**3:
            raise ValueError("Too many cubes")
        for x, y, z in incoming:
            if z and (x, y, z-1) not in incoming:
                raise ValueError("A cube needs support below it")
        self.cells = incoming

    def _coordinate(self, value):
        if not isinstance(value, (list, tuple)) or len(value) != 3 or any(type(n) is not int or not 0 <= n < self.SIZE for n in value):
            raise ValueError("Cube coordinate outside the grid")
        return tuple(value)

    def toggle(self, x, y, z):
        cell = self._coordinate((x, y, z))
        if cell in self.cells:
            if (x, y, z+1) in self.cells:
                return False
            self.cells.remove(cell)
        else:
            if z and (x, y, z-1) not in self.cells:
                return False
            self.cells.add(cell)
        return True

    def generate(self, count):
        if type(count) is not int or not 0 <= count <= self.SIZE**3:
            raise ValueError("Cube count must be 0 to 216")
        span = next((n for n in range(1,self.SIZE+1) if n**3 >= count),self.SIZE)
        self.cells = {(i % span, (i//span) % span, i//span**2) for i in range(count)}

    def projection(self, view):
        # Front is viewed from negative Y, right side from positive X.
        axes = {"front": (0, 2), "side": (1, 2), "top": (0, 1)}
        if view not in axes:
            raise ValueError("Unknown projection")
        a, b = axes[view]
        return frozenset((cell[a], cell[b]) for cell in self.cells)

    def column_heights(self):
        return {(x, y): sum((x, y, z) in self.cells for z in range(self.SIZE))
                for x in range(self.SIZE) for y in range(self.SIZE)}

    def to_dict(self):
        return {"cells": [list(cell) for cell in sorted(self.cells)]}

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict) or not isinstance(value.get("cells"), list) or len(value["cells"]) > cls.SIZE**3:
            raise ValueError("Invalid cube arrangement")
        return cls(value["cells"])


def cube_mesh(arrangement):
    """Boundary faces only, so adjacent cubes never show doubled internal faces."""
    vertices, faces, groups = [], [], []
    specs = (
        ((-1, 0, 0), ((0,0,0),(0,1,0),(0,1,1),(0,0,1))),
        ((1, 0, 0), ((1,0,0),(1,0,1),(1,1,1),(1,1,0))),
        ((0, -1, 0), ((0,0,0),(0,0,1),(1,0,1),(1,0,0))),
        ((0, 1, 0), ((0,1,0),(1,1,0),(1,1,1),(0,1,1))),
        ((0, 0, -1), ((0,0,0),(1,0,0),(1,1,0),(0,1,0))),
        ((0, 0, 1), ((0,0,1),(0,1,1),(1,1,1),(1,0,1))),
    )
    for x, y, z in sorted(arrangement.cells):
        # A block keeps its color identity when another block is inserted or
        # removed earlier in the traversal, including undo and saved exercises.
        group = x + arrangement.SIZE * (y + arrangement.SIZE * z)
        for (dx, dy, dz), corners in specs:
            if (x+dx, y+dy, z+dz) in arrangement.cells:
                continue
            start = len(vertices)
            vertices.extend((x+a-3, y+b-3, z+c-2) for a,b,c in corners)
            faces.append(tuple(range(start, start+4)))
            groups.append(group)
    return Solid("cubes", 4, tuple(vertices), tuple(faces), tuple(groups), (), (), (), {})
