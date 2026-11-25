.text
.balign 16
.globl chk
chk:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	sext.w t0, a0
	sll t2, t0, 3
	sext.w t0, a1
	sll t3, t0, 2
	li t1, 0
	li t0, 0
.L1:
	lw t4, glo1
	slt t5, t1, t4
	beqz t5, .L11
	ld t5, glo3
	add a2, t5, t2
	ld a3, 0(a2)
	sext.w a2, t1
	sll a4, a2, 2
	add a3, a3, a4
	lw a3, 0(a3)
	addw t0, a3, t0
	sll a2, a2, 3
	add a2, t5, a2
	ld a2, 0(a2)
	add a2, a2, t3
	lw a2, 0(a2)
	addw t0, t0, a2
	addw a2, a0, t1
	slt a4, a2, t4
	addw a3, a1, t1
	slt a6, a3, t4
	and t4, a4, a6
	sext.w a2, a2
	sll a2, a2, 3
	sext.w a3, a3
	sll a5, a3, 2
	beqz t4, .L4
	add t4, t5, a2
	ld t4, 0(t4)
	add t4, t4, a5
	lw t4, 0(t4)
	addw t0, t0, t4
.L4:
	subw t4, a1, t1
	slt a3, t4, 0
	xor a3, a3, 1
	and a4, a4, a3
	sext.w t4, t4
	sll t4, t4, 2
	beqz a4, .L6
	add a2, t5, a2
	ld a2, 0(a2)
	add a2, a2, t4
	lw a2, 0(a2)
	addw t0, a2, t0
.L6:
	subw a2, a0, t1
	slt a4, a2, 0
	xor a4, a4, 1
	and a6, a6, a4
	sext.w a2, a2
	sll a2, a2, 3
	beqz a6, .L8
	add a6, t5, a2
	ld a6, 0(a6)
	add a5, a5, a6
	lw a5, 0(a5)
	addw t0, a5, t0
.L8:
	and a3, a3, a4
	beqz a3, .L10
	add t5, t5, a2
	ld t5, 0(t5)
	add t4, t4, t5
	lw t4, 0(t4)
	addw t0, t4, t0
.L10:
	addw t1, t1, 1
	j .L1
.L11:
	mv a0, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type chk, @function
.size chk, .-chk
/* end function chk */

.text
.balign 16
.globl go
go:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -64
	sd s1, 0(sp)
	sd s2, 8(sp)
	sd s3, 16(sp)
	sd s4, 24(sp)
	sd s5, 32(sp)
	mv s1, a0
	lw t0, glo1
	xor t0, s1, t0
	seqz t0, t0
	bnez t0, .L20
	sext.w t0, s1
	sll s2, t0, 2
	addw s4, s1, 1
	li s3, 0
.L15:
	lw t0, glo1
	slt t0, s3, t0
	beqz t0, .L19
	mv a1, s1
	mv a0, s3
	call chk
	mv t0, a0
	xor t0, t0, 0
	seqz t0, t0
	beqz t0, .L18
	ld t0, glo3
	sext.w t1, s3
	sll s5, t1, 3
	add t0, t0, s5
	ld t0, 0(t0)
	add t1, t0, s2
	lw t0, 0(t1)
	addw t0, t0, 1
	sw t0, 0(t1)
	mv a0, s4
	call go
	ld t0, glo3
	add t0, s5, t0
	ld t0, 0(t0)
	add t1, s2, t0
	lw t0, 0(t1)
	li t2, 1
	subw t0, t0, t2
	sw t0, 0(t1)
.L18:
	addw s3, s3, 1
	j .L15
.L19:
	li a0, 0
	j .L21
.L20:
	lw t0, glo2
	addw t0, t0, 1
	sw t0, glo2, t6
	li a0, 0
.L21:
	ld s1, 0(sp)
	ld s2, 8(sp)
	ld s3, 16(sp)
	ld s4, 24(sp)
	ld s5, 32(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type go, @function
.size go, .-go
/* end function go */

.text
.balign 16
.globl main
main:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -32
	sd s1, 0(sp)
	li t0, 8
	sw t0, glo1, t6
	li a1, 8
	li a0, 8
	call calloc
	mv t0, a0
	sd t0, glo3, t6
	li s1, 0
.L23:
	lw a0, glo1
	slt t0, s1, a0
	beqz t0, .L25
	li a1, 4
	call calloc
	mv t0, a0
	ld t1, glo3
	sext.w t2, s1
	sll t2, t2, 3
	add t1, t1, t2
	sd t0, 0(t1)
	addw s1, s1, 1
	j .L23
.L25:
	li a0, 0
	call go
	lw t0, glo2
	xor t0, t0, 92
	snez a0, t0
	ld s1, 0(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type main, @function
.size main, .-main
/* end function main */

.data
.balign 8
glo1:
	.int 0
/* end data */

.data
.balign 8
glo2:
	.int 0
/* end data */

.data
.balign 8
glo3:
	.quad 0
/* end data */

.section .note.GNU-stack,"",@progbits
