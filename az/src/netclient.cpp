// The worker's side of the server protocol (az/python/tkaz/wire.py, design 7.2).
#include "worker.h"

#include <cerrno>
#include <cstring>

#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

namespace tkaz {

namespace {

constexpr uint32_t kVersion = 1;
constexpr uint32_t kRequest = 0x51524B54, kReply = 0x50524B54;       // "TKRQ", "TKRP"
constexpr uint32_t kRequestNear = 0x4E524B54, kReplyNear = 0x4E504B54;   // "TKRN", "TKPN": with the nearness of a win
constexpr uint32_t kHello = 0x49484B54, kWelcome = 0x4F484B54;       // "TKHI", "TKHO"
constexpr uint32_t kError = 0x52454B54;                              // "TKER"

template <class T>
void put(std::vector<uint8_t>& out, const T* data, size_t count) {
    const uint8_t* p = reinterpret_cast<const uint8_t*>(data);
    out.insert(out.end(), p, p + count * sizeof(T));
}

}  // namespace

void packRequest(uint32_t network, const std::vector<const Encoded*>& batch, std::vector<uint8_t>& out, bool near) {
    size_t moves = 0, caps = 0;
    for (const Encoded* e : batch) {
        moves += e->moves();
        caps += e->capSq.size();
    }
    out.clear();
    out.reserve(24 + batch.size() * (NSQ * 2 + size_t(kPlanes) * NSQ + size_t(kGlobals) * 4 + 4) + moves * 8 + caps * 6);
    const uint32_t header[6] = {near ? kRequestNear : kRequest, kVersion, network, uint32_t(batch.size()), uint32_t(moves), uint32_t(caps)};
    put(out, header, 6);
    for (const Encoded* e : batch) put(out, e->board, NSQ);
    for (const Encoded* e : batch) put(out, &e->planes[0][0], size_t(kPlanes) * NSQ);
    for (const Encoded* e : batch) put(out, e->global, size_t(kGlobals));
    for (const Encoded* e : batch) {
        const uint32_t n = uint32_t(e->moves());
        put(out, &n, 1);
    }
    for (const Encoded* e : batch) put(out, e->from.data(), e->from.size());
    for (const Encoded* e : batch) put(out, e->to.data(), e->to.size());
    for (const Encoded* e : batch) put(out, e->flags.data(), e->flags.size());
    for (const Encoded* e : batch) put(out, e->ncap.data(), e->ncap.size());
    for (const Encoded* e : batch) put(out, e->royalsCaptured.data(), e->royalsCaptured.size());
    for (const Encoded* e : batch) put(out, e->royalsAfter.data(), e->royalsAfter.size());
    uint32_t first = 0;
    for (const Encoded* e : batch) {
        for (uint16_t m : e->capMove) {
            const uint32_t index = first + m;
            put(out, &index, 1);
        }
        first += uint32_t(e->moves());
    }
    for (const Encoded* e : batch) put(out, e->capSq.data(), e->capSq.size());
}

uint32_t valueChecksum(const PieceValues& v) {
    std::vector<float> table(size_t(kTokens) + 1, 0.0f);
    for (int id = 1; id < kTokens; ++id) table[size_t(id)] = v.of(Piece(id));
    table[size_t(kTokens)] = v.lastRoyal;
    uint32_t h = 2166136261u;
    const uint8_t* p = reinterpret_cast<const uint8_t*>(table.data());
    for (size_t i = 0; i < table.size() * 4; ++i) h = (h ^ p[i]) * 16777619u;
    return h;
}

namespace {

class SocketEvaluator : public Evaluator {
public:
    ~SocketEvaluator() override {
        if (fd_ >= 0) ::close(fd_);
    }

    std::string open(const std::string& address, const PieceValues& values) {
        const size_t colon = address.rfind(':');
        if (colon == std::string::npos) return "the server address is host:port";
        const std::string host = address.substr(0, colon), port = address.substr(colon + 1);
        addrinfo hints{};
        hints.ai_family = AF_UNSPEC;
        hints.ai_socktype = SOCK_STREAM;
        addrinfo* list = nullptr;
        if (getaddrinfo(host.c_str(), port.c_str(), &hints, &list) != 0 || !list) return "cannot resolve " + address;
        for (addrinfo* a = list; a && fd_ < 0; a = a->ai_next) {
            const int fd = ::socket(a->ai_family, a->ai_socktype, a->ai_protocol);
            if (fd < 0) continue;
            if (::connect(fd, a->ai_addr, a->ai_addrlen) == 0) fd_ = fd;
            else ::close(fd);
        }
        freeaddrinfo(list);
        if (fd_ < 0) return "cannot connect to " + address;
        const int one = 1;
        setsockopt(fd_, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
        timeval tv{};
        tv.tv_sec = 600;      // a server that does not answer in ten minutes is taken for dead
        setsockopt(fd_, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        setsockopt(fd_, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
        const uint32_t hello[6] = {kHello, kVersion, uint32_t(kTokens), uint32_t(kPlanes), uint32_t(kGlobals), valueChecksum(values)};
        uint32_t answer[6];
        if (!sendAll(hello, sizeof(hello)) || !recvAll(answer, sizeof(answer))) return "no handshake with " + address;
        if (answer[0] != kWelcome) return "the server at " + address + " does not speak this protocol";
        switch (answer[2]) {
            case 0: return "";
            case 1: return "the server refused: another version of the frames";
            case 2: return "the server refused: another encoder (tokens, planes or global features)";
            case 3: return "the server refused: other piece values";
            default: return "the server refused (" + std::to_string(answer[2]) + ")";
        }
    }

    std::string evaluate(uint32_t network, const std::vector<const Encoded*>& batch, std::vector<float>& values,
                         std::vector<float>& logits) override {
        return ask(network, batch, values, logits, nullptr);
    }
    std::string evaluateNear(uint32_t network, const std::vector<const Encoded*>& batch, std::vector<float>& values,
                             std::vector<float>& logits, std::vector<float>& near) override {
        return ask(network, batch, values, logits, &near);
    }

private:
    // The reply to a request: value logits [n, 3], with `near` the nearness [n, 2], then one logit per move.
    std::string ask(uint32_t network, const std::vector<const Encoded*>& batch, std::vector<float>& values, std::vector<float>& logits,
                    std::vector<float>* near) {
        packRequest(network, batch, frame_, near != nullptr);
        if (!sendAll(frame_.data(), frame_.size())) return std::string("sending to the server: ") + std::strerror(errno);
        uint32_t header[6];
        if (!recvAll(header, sizeof(header))) return "the server closed the connection or did not answer";
        if (header[0] == kError) {
            if (header[3] == 1) return "the server has no network " + std::to_string(network);
            return "the server refused a frame (" + std::to_string(header[3]) + ")";
        }
        size_t moves = 0;
        for (const Encoded* e : batch) moves += e->moves();
        if (header[0] != (near ? kReplyNear : kReply) || header[3] != batch.size() || header[4] != moves) return "the reply does not fit the request";
        const size_t extra = near ? batch.size() * 2 : 0;
        half_.resize(batch.size() * 3 + extra + moves);
        if (!recvAll(half_.data(), half_.size() * 2)) return "the server closed the connection or did not answer";
        values.resize(batch.size() * 3);
        logits.resize(moves);
        for (size_t i = 0; i < values.size(); ++i) values[i] = fromHalf(half_[i]);
        if (near) {
            near->resize(extra);
            for (size_t i = 0; i < extra; ++i) (*near)[i] = fromHalf(half_[values.size() + i]);
        }
        for (size_t i = 0; i < moves; ++i) logits[i] = fromHalf(half_[values.size() + extra + i]);
        return "";
    }

    bool sendAll(const void* data, size_t size) {
        const char* p = static_cast<const char*>(data);
        while (size > 0) {
            const ssize_t k = ::send(fd_, p, size, MSG_NOSIGNAL);
            if (k <= 0) {
                if (k < 0 && errno == EINTR) continue;
                return false;
            }
            p += k;
            size -= size_t(k);
        }
        return true;
    }
    bool recvAll(void* data, size_t size) {
        char* p = static_cast<char*>(data);
        while (size > 0) {
            const ssize_t k = ::recv(fd_, p, size, 0);
            if (k <= 0) {
                if (k < 0 && errno == EINTR) continue;
                return false;
            }
            p += k;
            size -= size_t(k);
        }
        return true;
    }

    int fd_ = -1;
    std::vector<uint8_t> frame_;
    std::vector<uint16_t> half_;
};

}  // namespace

EvaluatorFactory socketEvaluator(const std::string& address, const PieceValues& values) {
    return [address, &values](std::string& error) -> std::unique_ptr<Evaluator> {
        auto e = std::make_unique<SocketEvaluator>();
        error = e->open(address, values);
        if (!error.empty()) return nullptr;
        return e;
    };
}

}  // namespace tkaz
