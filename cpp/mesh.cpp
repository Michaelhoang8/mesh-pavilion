// Mesh Pavilion: indexed-surface diagnostics and attributed planar sections.
// No fast-math: comparisons and degeneracy classification form part of the contract.
#include "vendor/json.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

using json = nlohmann::json;
using V = std::array<double, 3>;
using F = std::array<int, 3>;
using E = std::pair<int, int>;
constexpr int MAX_FACES = 20000, MAX_VERTICES = 60000;
V sub(V a, V b) {
  return {a[0] - b[0], a[1] - b[1], a[2] - b[2]};
}
V add(V a, V b) {
  return {a[0] + b[0], a[1] + b[1], a[2] + b[2]};
}
V mul(V a, double s) {
  return {a[0] * s, a[1] * s, a[2] * s};
}
double dot(V a, V b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
V cross(V a, V b) {
  return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}
double norm(V a) {
  return std::sqrt(dot(a, a));
}
E edge(int a, int b) {
  return std::minmax(a, b);
}
struct Mesh {
  std::vector<V> vertices;
  std::vector<F> faces;
};
double number(const json &j, double bound) {
  if (!j.is_number())
    throw std::runtime_error("Expected a finite number");
  const double x = j.get<double>();
  if (!std::isfinite(x) || std::abs(x) > bound)
    throw std::runtime_error("Number outside finite bound");
  return x;
}
V vector3(const json &j, double bound) {
  if (!j.is_array() || j.size() != 3)
    throw std::runtime_error("Expected a three-element vector");
  return {number(j[0], bound), number(j[1], bound), number(j[2], bound)};
}
Mesh readMesh(const json &j) {
  const auto &v = j.at("vertices"), &f = j.at("faces");
  if (!v.is_array() || v.size() < 3 || v.size() > MAX_VERTICES || !f.is_array() || f.empty() ||
      f.size() > MAX_FACES)
    throw std::runtime_error("Mesh exceeds vertex/triangle bounds");
  Mesh m;
  for (const auto &p : v)
    m.vertices.push_back(vector3(p, 100000));
  for (const auto &row : f) {
    if (!row.is_array() || row.size() != 3)
      throw std::runtime_error("Only triangles are supported");
    F t{};
    for (int k = 0; k < 3; ++k) {
      if (!row[k].is_number_integer())
        throw std::runtime_error("Face indices must be integers");
      auto i = row[k].get<long long>();
      if (i < 0 || i >= static_cast<long long>(v.size()))
        throw std::runtime_error("Face index out of range");
      t[k] = static_cast<int>(i);
    }
    m.faces.push_back(t);
  }
  return m;
}
struct Use {
  int face;
  int direction;
};
struct Audit {
  json result;
  std::vector<int> flips;
  bool repairable;
};
Audit audit(const Mesh &m) {
  const int nf = static_cast<int>(m.faces.size()), nv = static_cast<int>(m.vertices.size());
  std::map<E, std::vector<Use>> edges;
  std::vector<std::vector<int>> incident(nv);
  std::map<F, int> unique;
  std::vector<int> duplicate, degenerate;
  std::vector<double> areas(nf);
  long double area = 0;
  for (int i = 0; i < nf; ++i) {
    const auto &f = m.faces[i];
    auto sorted = f;
    std::sort(sorted.begin(), sorted.end());
    if (!unique.emplace(sorted, i).second)
      duplicate.push_back(i);
    const V a = m.vertices[f[0]], b = m.vertices[f[1]], c = m.vertices[f[2]];
    areas[i] = norm(cross(sub(b, a), sub(c, a))) * 0.5;
    area += areas[i];
    if (areas[i] == 0)
      degenerate.push_back(i);
    for (int k = 0; k < 3; ++k) {
      const int x = f[k], y = f[(k + 1) % 3];
      edges[edge(x, y)].push_back({i, x < y ? 1 : -1});
      incident[x].push_back(i);
    }
  }
  std::vector<std::vector<std::pair<int, int>>> adj(nf);
  json boundary = json::array(), overfull = json::array(), winding = json::array();
  for (const auto &[e, uses] : edges) {
    if (uses.size() == 1)
      boundary.push_back({e.first, e.second});
    if (uses.size() > 2)
      overfull.push_back({e.first, e.second});
    // All edge-neighbours belong to one component; parity only defined for two.
    for (size_t i = 1; i < uses.size(); ++i) {
      const auto a = uses[0], b = uses[i];
      const int parity = a.direction == b.direction;
      adj[a.face].push_back({b.face, parity});
      adj[b.face].push_back({a.face, parity});
    }
    if (uses.size() == 2 && uses[0].direction == uses[1].direction)
      winding.push_back({e.first, e.second});
  }
  std::vector<int> badVertices;
  for (int v = 0; v < nv; ++v) {
    if (incident[v].empty())
      continue;
    std::map<int, std::vector<int>> link;
    bool valid = true;
    for (int fi : incident[v]) {
      const auto f = m.faces[fi];
      std::vector<int> other;
      for (int x : f)
        if (x != v)
          other.push_back(x);
      if (other.size() != 2 || other[0] == other[1]) {
        valid = false;
        break;
      }
      link[other[0]].push_back(other[1]);
      link[other[1]].push_back(other[0]);
    }
    if (valid) {
      int ends = 0;
      for (const auto &[x, neighbors] : link) {
        (void)x;
        if (neighbors.size() == 1)
          ++ends;
        else if (neighbors.size() != 2)
          valid = false;
      }
      if (ends != 0 && ends != 2)
        valid = false;
      std::set<int> visited;
      std::queue<int> q;
      q.push(link.begin()->first);
      while (!q.empty()) {
        int x = q.front();
        q.pop();
        if (!visited.insert(x).second)
          continue;
        for (int y : link[x])
          q.push(y);
      }
      if (visited.size() != link.size())
        valid = false;
    }
    if (!valid)
      badVertices.push_back(v);
  }
  std::vector<int> parity(nf, -1), component(nf, -1), flips;
  json components = json::array();
  bool orientable = true;
  for (int seed = 0; seed < nf; ++seed)
    if (parity[seed] < 0) {
      std::queue<int> q;
      q.push(seed);
      parity[seed] = 0;
      std::vector<int> fs;
      bool consistent = true;
      while (!q.empty()) {
        int x = q.front();
        q.pop();
        fs.push_back(x);
        component[x] = static_cast<int>(components.size());
        for (auto [y, p] : adj[x]) {
          int expected = parity[x] ^ p;
          if (parity[y] < 0) {
            parity[y] = expected;
            q.push(y);
          } else if (parity[y] != expected)
            consistent = false;
        }
      }
      orientable = orientable && consistent;
      std::vector<int> ones, zeros;
      std::set<int> vs;
      std::set<E> es;
      long double ca = 0, cv = 0;
      bool closed = true, oriented = true, regular = true;
      for (int fi : fs) {
        (parity[fi] ? ones : zeros).push_back(fi);
        const auto f = m.faces[fi];
        ca += areas[fi];
        if (areas[fi] == 0)
          regular = false;
        for (int k = 0; k < 3; ++k) {
          vs.insert(f[k]);
          es.insert(edge(f[k], f[(k + 1) % 3]));
        }
      }
      const V origin = m.vertices[*vs.begin()];
      for (int fi : fs) {
        const auto f = m.faces[fi];
        cv += static_cast<long double>(
                  dot(sub(m.vertices[f[0]], origin),
                      cross(sub(m.vertices[f[1]], origin), sub(m.vertices[f[2]], origin)))) /
              6;
      }
      for (const auto &e : es) {
        const auto &u = edges[e];
        if (u.size() != 2)
          closed = false;
        if (u.size() == 2 && u[0].direction == u[1].direction)
          oriented = false;
        if (u.size() > 2)
          regular = false;
      }
      for (int v : badVertices)
        if (vs.count(v))
          regular = false;
      for (int fi : duplicate)
        if (component[fi] == static_cast<int>(components.size()))
          regular = false;
      auto chosen = ones.size() <= zeros.size() ? ones : zeros;
      if (consistent)
        flips.insert(flips.end(), chosen.begin(), chosen.end());
      json volume = nullptr;
      if (closed && oriented && regular)
        volume = static_cast<double>(cv);
      components.push_back({{"faces", fs.size()},
                            {"vertices", vs.size()},
                            {"edges", es.size()},
                            {"euler", static_cast<int>(vs.size()) - static_cast<int>(es.size()) +
                                          static_cast<int>(fs.size())},
                            {"closed", closed},
                            {"manifold", regular},
                            {"orientable", consistent},
                            {"area", static_cast<double>(ca)},
                            {"signed_volume", volume}});
    }
  std::sort(flips.begin(), flips.end());
  const bool repairable = orientable && overfull.empty() && badVertices.empty() &&
                          duplicate.empty() && degenerate.empty();
  V low = m.vertices[0], high = low;
  for (auto v : m.vertices)
    for (int k = 0; k < 3; ++k) {
      low[k] = std::min(low[k], v[k]);
      high[k] = std::max(high[k], v[k]);
    }
  int unused = 0;
  for (const auto &x : incident)
    if (x.empty())
      ++unused;
  json result = {{"vertices", nv},
                 {"triangles", nf},
                 {"edges", edges.size()},
                 {"area", static_cast<double>(area)},
                 {"bounds", {low, high}},
                 {"boundary_edges", boundary},
                 {"nonmanifold_edges", overfull},
                 {"winding_edges", winding},
                 {"nonmanifold_vertices", badVertices},
                 {"duplicate_faces", duplicate},
                 {"degenerate_faces", degenerate},
                 {"unused_vertices", unused},
                 {"components", components},
                 {"repairable", repairable},
                 {"flip_faces", repairable ? json(flips) : json::array()}};
  return {result, flips, repairable};
}
struct Node {
  std::string key;
  V p;
  std::array<double, 2> uv;
};
struct Segment {
  int a, b;
  std::vector<int> faces;
};
double orient(std::array<double, 2> a, std::array<double, 2> b, std::array<double, 2> c) {
  return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
}
bool intersect(std::array<double, 2> a, std::array<double, 2> b, std::array<double, 2> c,
               std::array<double, 2> d, double eps) {
  for (int k = 0; k < 2; ++k)
    if (std::max(a[k], b[k]) + eps < std::min(c[k], d[k]) ||
        std::max(c[k], d[k]) + eps < std::min(a[k], b[k]))
      return false;
  const double t = eps * std::max({std::hypot(a[0] - b[0], a[1] - b[1]),
                                   std::hypot(c[0] - d[0], c[1] - d[1]), eps});
  double o1 = orient(a, b, c), o2 = orient(a, b, d), o3 = orient(c, d, a), o4 = orient(c, d, b);
  return !((o1 > t && o2 > t) || (o1 < -t && o2 < -t) || (o3 > t && o4 > t) ||
           (o3 < -t && o4 < -t));
}
json section(const Mesh &m, V normal, double offset, double eps) {
  normal = mul(normal, 1 / norm(normal));
  int axis = 0;
  for (int k = 1; k < 3; ++k)
    if (std::abs(normal[k]) < std::abs(normal[axis]))
      axis = k;
  V ref{0, 0, 0};
  ref[axis] = 1;
  V u = cross(ref, normal);
  u = mul(u, 1 / norm(u));
  V v = cross(normal, u), origin = mul(normal, offset);
  std::vector<double> d;
  std::vector<int> s;
  for (auto p : m.vertices) {
    double x = dot(normal, p) - offset;
    d.push_back(x);
    s.push_back(x > eps ? 1 : x < -eps ? -1 : 0);
  }
  std::vector<Node> nodes;
  std::map<std::string, int> nodeIndex;
  std::vector<Segment> segs;
  std::map<E, int> segmentIndex;
  auto node = [&](int a, int b) -> int {
    std::string key;
    V p;
    if (a == b) {
      key = "v:" + std::to_string(a);
      p = sub(m.vertices[a], mul(normal, d[a]));
    } else {
      auto e = edge(a, b);
      a = e.first;
      b = e.second;
      key = "e:" + std::to_string(a) + ":" + std::to_string(b);
      const double t = d[a] / (d[a] - d[b]);
      p = add(m.vertices[a], mul(sub(m.vertices[b], m.vertices[a]), t));
    }
    auto old = nodeIndex.find(key);
    if (old != nodeIndex.end())
      return old->second;
    int id = static_cast<int>(nodes.size());
    V rel = sub(p, origin);
    nodes.push_back({key, p, {dot(rel, u), dot(rel, v)}});
    nodeIndex[key] = id;
    return id;
  };
  std::vector<int> coplanar, tangent;
  int tested = 0;
  for (int fi = 0; fi < static_cast<int>(m.faces.size()); ++fi) {
    auto f = m.faces[fi];
    int zeros = 0;
    for (int x : f)
      if (s[x] == 0)
        ++zeros;
    if (zeros == 3) {
      coplanar.push_back(fi);
      continue;
    }
    if (zeros == 0 && s[f[0]] == s[f[1]] && s[f[1]] == s[f[2]])
      continue;
    ++tested;
    std::set<int> ids;
    for (int k = 0; k < 3; ++k) {
      int a = f[k], b = f[(k + 1) % 3];
      if (s[a] == 0)
        ids.insert(node(a, a));
      if (s[a] * s[b] < 0)
        ids.insert(node(a, b));
    }
    if (ids.size() == 1) {
      tangent.push_back(fi);
      continue;
    }
    if (ids.size() != 2)
      continue;
    auto it = ids.begin();
    int a = *it++, b = *it;
    auto e = edge(a, b);
    auto found = segmentIndex.find(e);
    if (found == segmentIndex.end()) {
      segmentIndex[e] = static_cast<int>(segs.size());
      segs.push_back({a, b, {fi}});
    } else
      segs[found->second].faces.push_back(fi);
  }
  std::vector<std::vector<int>> adjacency(nodes.size());
  long double length = 0;
  for (int i = 0; i < static_cast<int>(segs.size()); ++i) {
    auto x = segs[i];
    adjacency[x.a].push_back(i);
    adjacency[x.b].push_back(i);
    length += norm(sub(nodes[x.a].p, nodes[x.b].p));
  }
  json open = json::array(), branch = json::array();
  for (int i = 0; i < static_cast<int>(nodes.size()); ++i) {
    if (adjacency[i].size() == 1)
      open.push_back(i);
    if (adjacency[i].size() > 2)
      branch.push_back(i);
  }
  std::vector<bool> seen(nodes.size(), false);
  std::vector<std::vector<int>> loops;
  int openComponents = 0;
  for (int start = 0; start < static_cast<int>(nodes.size()); ++start)
    if (!seen[start] && !adjacency[start].empty()) {
      std::queue<int> q;
      q.push(start);
      seen[start] = true;
      std::vector<int> group;
      bool closed = true;
      while (!q.empty()) {
        int a = q.front();
        q.pop();
        group.push_back(a);
        if (adjacency[a].size() != 2)
          closed = false;
        for (int si : adjacency[a]) {
          auto z = segs[si];
          int b = z.a == a ? z.b : z.a;
          if (!seen[b]) {
            seen[b] = true;
            q.push(b);
          }
        }
      }
      if (!closed) {
        ++openComponents;
        continue;
      }
      std::vector<int> loop;
      int current = start, previous = -1;
      do {
        loop.push_back(current);
        const auto &adj = adjacency[current];
        int si = adj[0] == previous ? adj[1] : adj[0];
        auto z = segs[si];
        current = z.a == current ? z.b : z.a;
        previous = si;
        if (loop.size() > group.size())
          throw std::runtime_error("Section graph cycle invariant failed");
      } while (current != start);
      loops.push_back(loop);
    }
  // Sweep by segment minimum U. Bound candidate comparisons; no unchecked quadratic work.
  std::vector<int> order(segs.size());
  std::iota(order.begin(), order.end(), 0);
  auto minU = [&](int i) {
    auto e = segs[i];
    return std::min(nodes[e.a].uv[0], nodes[e.b].uv[0]);
  };
  std::sort(order.begin(), order.end(),
            [&](int a, int b) { return minU(a) < minU(b) || (minU(a) == minU(b) && a < b); });
  int crossing = 0;
  long long comparisons = 0;
  bool capped = false;
  std::vector<int> active;
  json zeroSegments = json::array();
  for (int i = 0; i < static_cast<int>(segs.size()); ++i)
    if (norm(sub(nodes[segs[i].a].p, nodes[segs[i].b].p)) <= eps)
      zeroSegments.push_back(i);
  for (int i : order) {
    const auto a = segs[i];
    active.erase(std::remove_if(active.begin(), active.end(),
                                [&](int j) {
                                  auto b = segs[j];
                                  return std::max(nodes[b.a].uv[0], nodes[b.b].uv[0]) + eps <
                                         minU(i);
                                }),
                 active.end());
    for (int j : active) {
      if (++comparisons > 2000000) {
        capped = true;
        break;
      }
      const auto b = segs[j];
      int shared = -1;
      for (int x : {a.a, a.b})
        if (x == b.a || x == b.b)
          shared = x;
      if (shared >= 0) {
        int ax = a.a == shared ? a.b : a.a, bx = b.a == shared ? b.b : b.a;
        auto p = nodes[shared].uv, q = nodes[ax].uv, r = nodes[bx].uv;
        const double lengthA = std::hypot(q[0] - p[0], q[1] - p[1]),
                     lengthB = std::hypot(r[0] - p[0], r[1] - p[1]);
        if (std::abs(orient(p, q, r)) <= eps * std::max({lengthA, lengthB, eps}) &&
            (q[0] - p[0]) * (r[0] - p[0]) + (q[1] - p[1]) * (r[1] - p[1]) > 0)
          ++crossing;
        continue;
      }
      if (intersect(nodes[a.a].uv, nodes[a.b].uv, nodes[b.a].uv, nodes[b.b].uv, eps))
        ++crossing;
    }
    if (capped)
      break;
    active.push_back(i);
  }
  auto inside = [&](std::array<double, 2> p, const std::vector<int> &loop) {
    bool yes = false;
    for (size_t i = 0, j = loop.size() - 1; i < loop.size(); j = i++) {
      auto a = nodes[loop[i]].uv, b = nodes[loop[j]].uv;
      if ((a[1] > p[1]) != (b[1] > p[1]) &&
          p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0])
        yes = !yes;
    }
    return yes;
  };
  size_t loopNodes = 0;
  for (const auto &loop : loops)
    loopNodes += loop.size();
  // Conservative upper bound for the independent point-in-polygon nesting pass.
  const bool nestingCapped = loops.size() > 1 && loopNodes * (loops.size() - 1) > 2000000;
  bool eligible = coplanar.empty() && tangent.empty() && open.empty() && branch.empty() &&
                  zeroSegments.empty() && crossing == 0 && !capped && !nestingCapped;
  json loopJson = json::array();
  long double netArea = 0;
  for (size_t li = 0; li < loops.size(); ++li) {
    auto &loop = loops[li];
    long double twice = 0;
    double perimeter = 0;
    const auto anchor = nodes[loop.front()].uv;
    for (size_t k = 0; k < loop.size(); ++k) {
      auto a = nodes[loop[k]], b = nodes[loop[(k + 1) % loop.size()]];
      // Subtract before multiplication: accumulating global products in long double
      // still cancels tiny areas far from the model origin.
      twice += static_cast<long double>(a.uv[0] - anchor[0]) * (b.uv[1] - anchor[1]) -
               static_cast<long double>(a.uv[1] - anchor[1]) * (b.uv[0] - anchor[0]);
      perimeter += norm(sub(a.p, b.p));
    }
    double absArea = static_cast<double>(std::abs(twice) / 2);
    int depth = 0;
    if (eligible) {
      for (size_t j = 0; j < loops.size(); ++j)
        if (j != li && inside(nodes[loop[0]].uv, loops[j]))
          ++depth;
      netArea += (depth % 2 ? -1 : 1) * absArea;
    }
    loopJson.push_back({{"nodes", loop},
                        {"absolute_shoelace_area", absArea},
                        {"perimeter", perimeter},
                        {"nesting_depth", eligible ? json(depth) : json(nullptr)}});
  }
  json nodeJson = json::array(), segmentJson = json::array();
  for (const auto &n : nodes)
    nodeJson.push_back({{"key", n.key}, {"point", n.p}, {"uv", n.uv}});
  for (const auto &e : segs)
    segmentJson.push_back({{"nodes", {e.a, e.b}}, {"source_faces", e.faces}});
  return {{"normal", normal},
          {"offset", offset},
          {"epsilon", eps},
          {"origin", origin},
          {"u", u},
          {"v", v},
          {"nodes", nodeJson},
          {"segments", segmentJson},
          {"loops", loopJson},
          {"length", static_cast<double>(length)},
          {"even_odd_area", eligible ? json(static_cast<double>(netArea)) : json(nullptr)},
          {"coplanar_faces", coplanar},
          {"tangent_faces", tangent},
          {"open_nodes", open},
          {"branch_nodes", branch},
          {"open_components", openComponents},
          {"zero_length_segments", zeroSegments},
          {"intersections", crossing},
          {"intersection_check_capped", capped},
          {"nesting_check_capped", nestingCapped},
          {"intersection_candidates", comparisons},
          {"triangles_intersected_or_tangent", tested}};
}
int main() {
  try {
    std::string raw;
    char c;
    while (std::cin.get(c)) {
      if (raw.size() >= 8000000)
        throw std::runtime_error("Input exceeds 8 MB");
      raw.push_back(c);
    }
    std::vector<std::set<std::string>> keys;
    auto callback = [&](int, json::parse_event_t e, json &j) {
      if (e == json::parse_event_t::object_start)
        keys.emplace_back();
      else if (e == json::parse_event_t::key && !keys.back().insert(j.get<std::string>()).second)
        throw std::runtime_error("Duplicate JSON key");
      else if (e == json::parse_event_t::object_end)
        keys.pop_back();
      return true;
    };
    auto input = json::parse(raw, callback);
    const std::set<std::string> expected = {"vertices", "faces",   "normal",
                                            "offset",   "epsilon", "repair"};
    std::set<std::string> actual;
    for (auto it = input.begin(); it != input.end(); ++it)
      actual.insert(it.key());
    if (actual != expected)
      throw std::runtime_error("Unexpected request fields");
    Mesh m = readMesh(input);
    V n = vector3(input.at("normal"), 1);
    if (norm(n) < 1e-12)
      throw std::runtime_error("Plane normal is zero");
    double offset = number(input.at("offset"), 200000), eps = number(input.at("epsilon"), 0.001);
    if (eps < 1e-10 || !input.at("repair").is_boolean())
      throw std::runtime_error("Invalid epsilon/repair setting");
    auto before = audit(m);
    bool repair = input.at("repair").get<bool>();
    if (repair && !before.repairable)
      throw std::runtime_error("Winding repair is unavailable for this topology");
    if (repair)
      for (int fi : before.flips)
        std::swap(m.faces[fi][1], m.faces[fi][2]);
    auto effective = repair ? audit(m) : before;
    json result = {{"schema", 1},
                   {"audit", before.result},
                   {"effective_audit", effective.result},
                   {"applied_flips", repair ? json(before.flips) : json::array()},
                   {"section", section(m, n, offset, eps)}};
    std::cout << result.dump() << '\n';
    return 0;
  } catch (const std::exception &e) {
    std::cerr << json({{"error", e.what()}}).dump() << '\n';
    return 2;
  }
}
