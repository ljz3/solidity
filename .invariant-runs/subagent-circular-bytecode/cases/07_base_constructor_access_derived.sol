contract Base {
    bytes public code;

    constructor() {
        code = type(Derived).creationCode;
    }
}

contract Derived is Base {}
